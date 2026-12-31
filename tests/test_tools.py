"""Tests for the scripts that run on the Thor: python3 -m unittest discover tests"""

import base64
import gzip
import hashlib
import json
import os
import re
import runpy
import struct
import subprocess
import tarfile
import tempfile
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
STICKS = REPO / "rootfs/usr/bin/thor-sticks"
HOOK = REPO / "rootfs/usr/lib/systemd/system-sleep/46-thor-bluetooth"
POWER_KEY = REPO / "rootfs/usr/lib/systemd/system-sleep/46-thor-power-key"
SUSPEND = REPO / "rootfs/usr/libexec/thor/suspend"
DOCKED = REPO / "rootfs/usr/libexec/thor/docked"
DOCK = REPO / "rootfs/usr/libexec/thor/dock"
HEADPHONES = REPO / "rootfs/usr/libexec/thor/headphones"
LID_SCREENS = REPO / "rootfs/usr/libexec/thor/lid-screens"
INTERCEPT = REPO / "rootfs/usr/libexec/armada/inputplumber-intercept"
TOUCH = REPO / "rootfs/usr/libexec/thor/use-touch-driver"
SCHEDUTIL = REPO / "rootfs/usr/libexec/thor/use-schedutil"
BATTERY = REPO / "rootfs/usr/bin/thor-battery"
LAYER = REPO / "build/make-layer.py"
CONVERTERS = REPO / "build/free-converters.py"
BACKGROUND = REPO / "rootfs/usr/bin/thor-background"
PROGRAMS = REPO / "rootfs/usr/share/thor/background.conf"
HIDE = REPO / "build/hide-apps.py"
CONDITIONS = REPO / "build/background-conditions.sh"
ESTIMATES = REPO / "rootfs/usr/libexec/armada/armada-steam-charging-eta"
AXES = ("leftx", "lefty", "rightx", "righty")


class Case(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def put(self, path, text, mode=0o644):
        path = self.root / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(mode)
        return path

    def run_tool(self, *command, **env):
        return subprocess.run([str(c) for c in command], capture_output=True, text=True,
                              env={**os.environ, "THOR_ROOT": str(self.root), **env})


class HideAppsTest(Case):
    def test_hides_only_the_listed_apps(self):
        listed = self.put("list", "# a comment\n\nsmall.desktop\nshown.desktop\ngone.desktop\n")
        apps = "usr/share/applications"
        small = self.put(f"{apps}/small.desktop",
                         "# licence\n[Desktop Entry]\nName=Small\nMimeType=text/plain;\n\n[Desktop Action new]\nName=New\n")
        shown = self.put(f"{apps}/shown.desktop", "[Desktop Entry]\nName=Shown\nNoDisplay=false")
        kept = self.put(f"{apps}/kept.desktop", "[Desktop Entry]\nName=Kept\n")
        done = self.run_tool(HIDE, listed, self.root)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(small.read_text(), "# licence\n[Desktop Entry]\nNoDisplay=true\nName=Small\n"
                                            "MimeType=text/plain;\n\n[Desktop Action new]\nName=New\n")
        self.assertEqual(shown.read_text(), "[Desktop Entry]\nNoDisplay=true\nName=Shown\n")
        self.assertEqual(kept.read_text(), "[Desktop Entry]\nName=Kept\n")
        self.assertIn("no gone.desktop", done.stdout)
        self.assertEqual(done.stdout.split("Apps with an icon:\n")[1], "  Kept (kept.desktop)\n")


class SticksTest(Case):
    def setUp(self):
        super().setUp()
        self.params = self.root / "sys/module/rsinput/parameters"
        for name, value in {"curve_left": 10, "curve_right": 10, "curve_bypass": 1,
                            "update_params": 0}.items():
            self.put(f"sys/module/rsinput/parameters/{name}", str(value))
        self.set_range(1408)
        self.put("proc/device-tree/compatible", "ayn,thor\0qcom,qcs8550\0")

    def set_range(self, value):
        for axis in AXES:
            self.put(f"sys/module/rsinput/parameters/axis_{axis}_min", str(-value))
            self.put(f"sys/module/rsinput/parameters/axis_{axis}_max", str(value))

    def param(self, name):
        return int((self.params / name).read_text())

    def test_sets_and_remembers_a_preset(self):
        result = self.run_tool(STICKS, "linear")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.param("curve_left"), self.param("curve_right")), (0, 0))
        self.assertIn("left: linear (0)", self.run_tool(STICKS).stdout)

    def test_sets_one_stick(self):
        self.run_tool(STICKS, "35", "right")
        self.assertEqual((self.param("curve_left"), self.param("curve_right")), (10, 35))

    def test_rejects_bad_strengths(self):
        for bad in ("101", "-1", "fast", "5.5"):
            self.assertNotEqual(self.run_tool(STICKS, "--", bad).returncode, 0, bad)
        self.assertEqual(self.param("curve_left"), 10)

    def test_boot_applies_saved_curve_and_real_range(self):
        self.run_tool(STICKS, "20", "left")
        self.put("sys/module/rsinput/parameters/curve_left", "60")
        result = self.run_tool(STICKS, "boot")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.param("curve_left"), 20)
        self.assertEqual(self.param("curve_bypass"), 0)
        self.assertEqual((self.param("axis_leftx_min"), self.param("axis_righty_max")), (-1045, 1045))
        self.assertEqual(self.param("update_params"), 1)

    def test_boot_keeps_a_calibration(self):
        self.put("sys/module/rsinput/parameters/axis_leftx_max", "1050")
        self.run_tool(STICKS, "boot")
        self.assertEqual((self.param("axis_leftx_max"), self.param("axis_lefty_max")), (1050, 1408))

    def test_boot_leaves_other_devices_alone(self):
        self.put("proc/device-tree/compatible", "ayn,odin2\0qcom,qcs8550\0")
        self.run_tool(STICKS, "boot")
        self.assertEqual(self.param("axis_leftx_max"), 1408)

    def test_starts_afresh_after_the_old_curve(self):
        self.put("etc/thor/sticks.conf", "left=60\nright=60\n")
        self.run_tool(STICKS, "boot")
        self.assertEqual((self.param("curve_left"), self.param("curve_right")), (10, 10))

    def test_default_matches_the_driver(self):
        header = (REPO / "driver/rsinput-curve.h").read_text(encoding="utf-8")
        self.assertRegex(header, r"RSINPUT_CURVE_DEFAULT\t10\n")
        self.assertIn("left: xbox (10)", self.run_tool(STICKS).stdout)

    def test_damaged_config_falls_back(self):
        self.put("etc/thor/stick-curve.conf", "left=banana\nnonsense\nright=30\n")
        self.assertEqual(self.run_tool(STICKS, "boot").returncode, 0)
        self.assertEqual((self.param("curve_left"), self.param("curve_right")), (10, 30))
        (self.root / "etc/thor/stick-curve.conf").write_bytes(b"\xff\xfe\x00")
        self.assertEqual(self.run_tool(STICKS, "boot").returncode, 0)
        self.assertEqual(self.param("curve_right"), 10)


class InterceptTest(Case):
    def test_pauses_the_curve_only_while_calibrating(self):
        script = self.put("inputplumber-intercept", INTERCEPT.read_text(), 0o755)
        self.put("inputplumber-intercept.armada", '#!/bin/sh\necho "armada $*"; exit 3\n', 0o755)
        bypass = self.put("bypass", "0")
        for mode, expected in (("overlay", "1"), ("status", "1"), ("reset", "0")):
            result = self.run_tool(script, mode, THOR_CURVE_BYPASS=str(bypass))
            self.assertEqual((result.stdout.strip(), result.returncode), (f"armada {mode}", 3))
            self.assertEqual(bypass.read_text().strip(), expected)


class BluetoothTest(Case):
    def setUp(self):
        super().setUp()
        self.log = self.root / "log"
        self.put("bin/rfkill", f'#!/bin/sh\necho "$*" >>"{self.log}"\nexit "${{RFKILL_EXIT:-0}}"\n', 0o755)
        self.radio("wlan", "0", "rfkill0")

    def radio(self, kind, soft, name="rfkill1"):
        self.put(f"rfkill/{name}/type", kind + "\n")
        self.put(f"rfkill/{name}/soft", soft + "\n")

    def hook(self, *args, **env):
        result = self.run_tool(HOOK, *args, THOR_RUN_DIR=str(self.root / "run"),
                               THOR_RFKILL_DIR=str(self.root / "rfkill"),
                               PATH=f"{self.root / 'bin'}:{os.environ['PATH']}", **env)
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.log.read_text().splitlines() if self.log.exists() else []
        self.log.unlink(missing_ok=True)
        return calls

    def test_turns_off_and_back_on(self):
        self.radio("bluetooth", "0")
        self.assertEqual(self.hook("pre", "suspend"), ["block bluetooth"])
        self.assertEqual(self.hook("post", "suspend"), ["unblock bluetooth"])
        self.assertEqual(self.hook("post", "suspend"), [])

    def test_stays_off_when_the_user_turned_it_off(self):
        self.radio("bluetooth", "1")
        self.assertEqual(self.hook("pre", "suspend") + self.hook("post", "suspend"), [])

    def test_no_adapter_or_other_sleep(self):
        self.assertEqual(self.hook("pre", "suspend"), [])
        self.radio("bluetooth", "0")
        self.assertEqual(self.hook("pre", "hibernate"), [])

    def test_failed_block_is_not_undone(self):
        self.radio("bluetooth", "0")
        self.hook("pre", "suspend", RFKILL_EXIT="1")
        self.assertEqual(self.hook("post", "suspend"), [])


class SchedutilTest(Case):
    def test_converts_saved_profiles_once(self):
        saved = ("[profile.eco]\ncpu_governor = conservative\nfan_curve = relaxed\n\n"
                 "[profile.performance]\ncpu_governor = conservative\n")
        config = self.put("etc/armada/power-profiles.conf", saved)
        self.assertEqual(self.run_tool(SCHEDUTIL).returncode, 0)
        self.assertEqual(config.read_text(), saved.replace("conservative", "schedutil", 1))
        self.assertTrue((self.root / "var/lib/thor/schedutil-applied").exists())

    def test_no_saved_profiles(self):
        self.assertEqual(self.run_tool(SCHEDUTIL).returncode, 0)
        self.assertFalse((self.root / "etc/armada/power-profiles.conf").exists())


class BatteryTest(Case):
    START = 1_800_000_000

    def history(self, kind, rows, name="Thor"):
        self.put(f"var/lib/upower/history-{kind}-{name}.dat",
                 "".join(f"{self.START + at}\t{value:.3f}\t{state}\n" for at, value, state in rows))

    def show(self, journal=(), boots=()):
        self.put("journal", "".join(json.dumps(entry) + "\n" for entry in journal))
        self.put("boots", json.dumps(list(boots)))
        self.put("bin/journalctl", f"#!/bin/sh\ncase \"$*\" in *--list-boots*) cat {self.root}/boots ;; "
                                   f"*) cat {self.root}/journal ;; esac\n", 0o755)
        done = self.run_tool(BATTERY, "--days", "100000", TZ="UTC", HOME=str(self.root / "home"),
                             PATH=f"{self.root}/bin:{os.environ['PATH']}")
        self.assertEqual(done.returncode, 0, done.stderr)
        table, _, self.note = done.stdout.partition("\n\n")
        return [re.split(r"  +", line.strip()) for line in table.splitlines()[1:]]

    def entry(self, at, message, boot="a"):
        return {"__REALTIME_TIMESTAMP": str((self.START + at) * 1_000_000), "MESSAGE_ID": message, "_BOOT_ID": boot}

    def test_tells_modes_downloads_and_sleep_apart(self):
        self.history("rate", [(0, 0, "unknown")] + [(at, 3 if at < 1200 else 15, "discharging")
                                                    for at in range(0, 3601, 60)]
                     # Asleep for two hours, then awake again.
                     + [(at, 2, "discharging") for at in range(10800, 11401, 60)]
                     + [(11460, 20, "charging"), (12000, 20, "charging")])
        self.history("charge", [(0, 80, "discharging"), (1200, 78, "discharging"), (2400, 60, "discharging"),
                                (3600, 41, "discharging"), (10800, 40, "discharging")])
        # A controller's battery is not ours.
        self.history("rate", [(0, 1, "discharging")], "Pad")
        lines = [f"[{time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(self.START + at))}] Current download rate: {speed} Mbps\n"
                 for at, speed in [(600, "0.000"), *((at, "512.250") for at in range(2520, 3601, 60))]]
        self.put("home/.local/share/Steam/logs/content_log.txt", "".join(lines))
        # The battery ran out in Game Mode: it never says that it stopped.
        rows = self.show([self.entry(1200, "39f53479d3a045ac8e11786248231fbf")],
                         [{"boot_id": "a", "last_entry": (self.START + 3600) * 1_000_000}])
        self.assertEqual([row[1:] for row in rows], [
            ["Desktop Mode", "20", "80% to 78%", "4%", "3.0 W"],
            ["Game Mode", "20", "78% to 60%", "22%", "15.0 W"],
            ["Game Mode, downloading", "20", "60% to 41%", "22%", "15.0 W"],
            ["Desktop Mode", "11", "40% to 40%", "2%", "2.0 W"]])
        self.assertEqual(self.note, "")

    def test_game_mode_ends_with_its_stop(self):
        self.history("rate", [(at, 4, "discharging") for at in range(0, 1201, 60)])
        rows = self.show([self.entry(0, "39f53479d3a045ac8e11786248231fbf"),
                          self.entry(600, "9d1aaa27d60140bd96365438aad20286")])
        self.assertEqual([row[1] for row in rows], ["Game Mode", "Desktop Mode"])

    def test_says_when_the_percentage_was_wrong(self):
        self.history("rate", [(at, 7, "discharging") for at in range(0, 1801, 60)])
        self.history("charge", [(0, 43, "discharging"), (1800, 3, "discharging")])
        self.assertEqual(self.show()[0][1:], ["Desktop Mode", "30", "43% to 3%", "15%", "7.0 W"])
        self.assertIn("it was wrong", self.note)

    def test_no_history(self):
        done = self.run_tool(BATTERY)
        self.assertEqual((done.returncode, done.stdout), (1, ""))


class BackgroundTest(Case):
    def setUp(self):
        super().setUp()
        self.put("usr/share/thor/background.conf", PROGRAMS.read_text())

    def test_everything_is_off_until_turned_on(self):
        self.assertNotIn(" on ", self.run_tool(BACKGROUND).stdout)
        self.assertEqual(self.run_tool(BACKGROUND, "on", "file-index").returncode, 0)
        self.assertTrue((self.root / "etc/thor/background/file-index").exists())
        self.assertRegex(self.run_tool(BACKGROUND).stdout, r"(?m)^file-index +on ")
        for _ in range(2):
            self.assertEqual(self.run_tool(BACKGROUND, "off", "file-index").returncode, 0)
        self.assertNotIn(" on ", self.run_tool(BACKGROUND).stdout)

    def test_refuses_unknown_and_missing_names(self):
        self.assertNotEqual(self.run_tool(BACKGROUND, "on", "../sticks").returncode, 0)
        self.assertNotEqual(self.run_tool(BACKGROUND, "on").returncode, 0)

    def test_conditions(self):
        units = self.root / "systemd"
        self.put("list", "# c\na | one.service user:two.service | x\n"
                         "b | gone.service user:app-b@autostart.service | y\n")
        self.put("systemd/system/one.service", "")
        self.put("systemd/user/two.service", "")
        self.put("autostart/b.desktop", "")
        result = self.run_tool(CONDITIONS, self.root / "list", units,
                               XDG_AUTOSTART=str(self.root / "autostart"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("gone.service", result.stdout)
        found = {str(p.parent.relative_to(units)): p.read_text().split("/")[-1].strip()
                 for p in units.rglob("60-thor-background.conf")}
        self.assertEqual(found, {"system/one.service.d": "a", "user/two.service.d": "a",
                                 "user/app-b@autostart.service.d": "b"})


class EstimatesTest(unittest.TestCase):
    def values(self, on_battery, **battery):
        module = runpy.run_path(str(ESTIMATES))
        return module["values"](battery.__getitem__, on_battery)

    def test_discharging(self):
        self.assertEqual(
            self.values(True, State=2, Percentage=57.123, TimeToFull=0, TimeToEmpty=7200),
            {"ac_status": "Disconnected", "battery_percent": "57.12",
             "battery_status": "Discharging", "secs_until_battery_full": -1,
             "secs_until_shutdown_request": 7200})

    def test_charging_ignores_the_other_estimate(self):
        result = self.values(False, State=1, Percentage=80, TimeToFull=600, TimeToEmpty=50)
        self.assertEqual((result["battery_status"], result["secs_until_battery_full"],
                          result["secs_until_shutdown_request"]), ("Charging", 600, -1))

    def test_full(self):
        result = self.values(False, State=4, Percentage=100, TimeToFull=0, TimeToEmpty=0)
        self.assertEqual((result["ac_status"], result["battery_status"]), ("Connected", "Full"))


class UpdaterTest(Case):
    """What the image does to Armada's updater, on a copy of the part it edits."""

    TARGET = """ARMADA_CANONICAL_REGISTRY="ghcr.io/armada-os/armada"
ARMADA_CHANNELS="stable beta testing"
armada_update_log() { echo "$*" >&2; }
armada_desired_channel() { echo stable; }
armada_update_target() {
    local ref="$1" booted=stable repository desired
    if [[ "$ref" == *ghcr.io/* ]]; then
        repository="ghcr.io/${ref##*ghcr.io/}"; repository="${repository%:*}"; desired=stable
    else
        repository="$ARMADA_CANONICAL_REGISTRY"
        desired="$(armada_desired_channel "$booted")"
    fi
    printf '%s %s\\n' "$repository" "$desired"
}
"""
    RELEASE = 'NAME="Armada"\nVERSION="1.a"\nVERSION_ID="44"\nBUILD_ID="1.a"\nPRETTY_NAME="Armada 1.a"\nIMAGE_VERSION="1.a"\n'

    def edit(self, target=TARGET):
        self.lib = self.put("usr/lib/armada/update-lib", target)
        self.release = self.put("usr/lib/os-release", self.RELEASE)
        return self.run_tool(REPO / "build/own-updates.py", "ghcr.io/me/armada", "1.a-thor.7")

    def test_never_falls_back_to_armada(self):
        result = self.edit()
        self.assertEqual(result.returncode, 0, result.stderr)
        lost = subprocess.run(["bash", "-c", f'source "{self.lib}"; armada_update_target ""'],
                              capture_output=True, text=True)
        self.assertEqual((lost.returncode, lost.stdout), (1, ""))

    def test_shows_our_version(self):
        self.edit()
        self.assertEqual(self.release.read_text(), self.RELEASE.replace("1.a", "1.a-thor.7"))
        self.assertEqual((self.root / "usr/share/thor/image").read_text(), "ghcr.io/me/armada\n")

    def test_stops_when_armada_changes_its_updater(self):
        self.assertNotEqual(self.edit(self.TARGET.replace("CANONICAL", "OTHER")).returncode, 0)


class UpdateTest(Case):
    IMAGE = "ghcr.io/me/armada"
    BACKEND = """import json, os, pathlib
ROOT = pathlib.Path(os.environ["THOR_ROOT"])
def privileged_request(action):
    return json.loads((ROOT / "state.json").read_text())
def privileged_command(action):
    return [str(ROOT / "bin/update-os")]
def confirm(message, yes):
    if not yes:
        raise RuntimeError("Cancelled")
"""

    def setUp(self):
        super().setUp()
        self.put("usr/lib/armada/armada_tools.py", self.BACKEND)
        self.put("usr/share/thor/image", self.IMAGE + "\n")
        self.put("bin/skopeo", '#!/bin/sh\n[ -n "$NEWEST" ] && echo "$NEWEST"\n', 0o755)
        self.put("bin/notify-send", '#!/bin/sh\necho "$*" >>"$THOR_ROOT/notified"\n', 0o755)
        # Keeps what Settings would show in the middle of it.
        self.put("bin/update-os", '#!/bin/sh\necho 0%\necho 42%\nsleep 0.5\ncp "$XDG_STATE_HOME/thor/update.json" "$THOR_ROOT/during.json"\n'
                                  '[ -e "$THOR_ROOT/after.json" ] || exit 7\ncp "$THOR_ROOT/after.json" "$THOR_ROOT/state.json"\n', 0o755)
        self.put("usr/lib/armada/version", "v1\n")

    def saved(self):
        return json.loads((self.root / "home/thor/update.json").read_text())

    def state(self, name, booted, staged=None, image=IMAGE):
        def deployment(version, source):
            return {"version": version, "image": f"{source}:stable"} if version else None
        self.put(name, json.dumps({"booted": deployment(booted, self.IMAGE if name == "after.json" else image),
                                   "staged": deployment(staged, image)}))

    def update(self, *args, newest="v2"):
        return self.run_tool(REPO / "rootfs/usr/bin/thor-update", *args, NEWEST=newest, XDG_STATE_HOME=str(self.root / "home"),
                             PATH=f"{self.root / 'bin'}:{os.environ['PATH']}")

    def test_installs_the_newest(self):
        self.state("state.json", "v1")
        self.state("after.json", "v1", "v2")
        self.assertIn("Run thor-update", self.update("status").stdout)
        result = self.update("--yes")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Installed v2. Restart", result.stdout)
        self.assertIn("Restart to finish", self.update().stdout)

    def test_up_to_date(self):
        self.state("state.json", "v2")
        self.assertIn("up to date", self.update().stdout)

    def test_does_nothing_without_a_yes(self):
        self.state("state.json", "v1")
        self.assertEqual(self.update().returncode, 1)
        self.assertIsNone(json.loads((self.root / "state.json").read_text())["staged"])

    def test_warns_before_restarting_into_another_image(self):
        self.state("state.json", "v1")
        self.state("after.json", "v1", "v2", image="ghcr.io/armada-os/armada")
        result = self.update("--yes")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Do not restart", result.stderr)

    def test_offline_and_other_images(self):
        self.state("state.json", "v1")
        self.assertIn("online", self.update(newest="").stderr)
        self.state("state.json", "v1", image="ghcr.io/me/armada-other")
        self.assertIn("armada-rebase", self.update().stderr)

    def test_announces_each_version_once(self):
        self.state("state.json", "v1")
        for newest in ("v1", "v2", "v2", "v3"):
            self.assertEqual(self.update("background", newest=newest).returncode, 0)
        self.assertEqual((self.root / "notified").read_text().count("Update available"), 2)
        self.assertTrue(self.saved()["available"])
        # systemd tries again later.
        self.assertEqual(self.update("background", newest="").returncode, 1)
        self.assertTrue(self.saved()["available"])

    def test_settings_follow_an_install(self):
        self.state("state.json", "v1")
        self.state("after.json", "v1", "v2")
        self.update("status")
        result = self.update("install")
        self.assertEqual(result.returncode, 0, result.stderr)
        during = json.loads((self.root / "during.json").read_text())
        self.assertEqual((bool(during["installing"]), during["percent"]), (True, 42))
        after = self.saved()
        self.assertEqual((after["waiting"], after["available"], after["installing"]), ("v2", False, None))
        self.assertIn("Restart to use it", (self.root / "notified").read_text())
        # And the restart into it.
        self.put("home/thor/update.json", json.dumps(after | {"boot": "earlier"}))
        self.put("usr/lib/armada/version", "v2\n")
        self.update("saved")
        after = self.saved()
        self.assertEqual((after["version"], after["waiting"], after["available"]), ("v2", None, False))

    def test_settings_show_what_went_wrong(self):
        self.state("state.json", "v1")
        self.update("status")
        self.assertNotEqual(self.update("install").returncode, 0)
        self.assertIn("did not finish", self.saved()["error"])
        self.assertTrue(self.saved()["available"])
        # Killed in the middle.
        self.put("home/thor/update.json", json.dumps(self.saved() | {"installing": 2 ** 30}))
        self.update("saved")
        self.assertIsNone(self.saved()["installing"])

    def test_never_offers_a_restart_into_another_image(self):
        self.state("state.json", "v1", "v2")
        state = json.loads((self.root / "state.json").read_text())
        state["staged"]["image"] = "ghcr.io/armada-os/armada:stable"
        self.put("state.json", json.dumps(state))
        self.assertIn("A restart would switch", self.update("status").stderr)
        self.update("saved")
        self.assertIsNone(self.saved()["waiting"])


class HeliumTest(Case):
    def test_the_first_start_brings_our_settings(self):
        """The rest of the command needs Helium itself, so it fails after that."""
        command = REPO / "rootfs/usr/bin/helium"
        ours = REPO / "rootfs/usr/share/thor/helium"
        text = command.read_text()
        self.assertIn("ours=/usr/share/thor/helium", text)
        self.assertIn('/usr/libexec/thor/helium-layout "$profile"', text)
        local = self.put("helium", text.replace("/usr/share/thor/helium", str(ours)), 0o755)
        profile = self.root / "config/net.imput.helium"
        self.run_tool(local, XDG_CONFIG_HOME=str(self.root / "config"))
        settings = profile / "Default/Preferences"
        self.assertEqual(json.loads(settings.read_text())["helium"]["browser"]["layout"], 2)
        self.assertEqual(json.loads((profile / "Local State").read_text())["helium"]["browser"]["ui_density"], 1)
        settings.write_text("the user's")
        self.run_tool(local, XDG_CONFIG_HOME=str(self.root / "config"))
        self.assertEqual(settings.read_text(), "the user's")

    def test_the_tab_button_is_ours(self):
        """Helium derives the name of our grid of tabs from its key."""
        ours = REPO / "rootfs/usr/share/thor/helium"
        key = base64.b64decode(json.loads((ours / "tabs/manifest.json").read_text())["key"])
        name = "".join(chr(ord("a") + int(digit, 16)) for digit in hashlib.sha256(key).hexdigest()[:32])
        extensions = json.loads((ours / "preferences.json").read_text())["extensions"]
        self.assertEqual(extensions["pinned_extensions"], [name])
        self.assertEqual(list(extensions["settings"]), [name])

        self.assertEqual(json.loads((ours / "preferences.json").read_text())["homepage"], f"chrome-extension://{name}/button")

    def test_each_start_brings_the_layout_back(self):
        ours = json.loads((REPO / "rootfs/usr/share/thor/helium/preferences.json").read_text())
        text = (REPO / "rootfs/usr/libexec/thor/helium-layout").read_text()
        tool = self.put("helium-layout", text.replace("/usr/share/thor/helium", str(REPO / "rootfs/usr/share/thor/helium")), 0o755)

        def bring(settings, name):
            path = self.put(f"{name}/Default/Preferences", json.dumps(settings))
            self.assertEqual(self.run_tool(tool, str(self.root / name)).returncode, 0)
            return json.loads(path.read_text())

        self.put("old/Local State", json.dumps({"helium": {"browser": {"ui_density": 0}}, "kept": 1}))
        old = {"browser": {"show_home_button": False, "own": 1}, "bookmark_bar": {"show_on_all_tabs": True},
               "helium": {"browser": {"show_menu_button": False, "layout": 0}, "completed_onboarding": True}}
        new = bring(old, "old")
        self.assertEqual(new["homepage"], ours["homepage"])
        self.assertEqual(new["browser"], ours["browser"] | {"own": 1})
        self.assertEqual(new["helium"], {"browser": ours["helium"]["browser"], "completed_onboarding": True})
        self.assertEqual(new["bookmark_bar"], {"show_on_all_tabs": True})
        self.assertEqual(json.loads((self.root / "old/Local State").read_text()), {"helium": {"browser": {"ui_density": 1}}, "kept": 1})
        # While Helium runs, its own program has the settings.
        (self.root / "old/SingletonLock").symlink_to(f"thor-{os.getpid()}")
        self.assertEqual(bring(old, "old"), old)

    def test_extensions_open_by_shortcut(self):
        tool = REPO / "rootfs/usr/libexec/thor/helium-extensions"
        own = json.loads((REPO / "rootfs/usr/share/thor/helium/preferences.json").read_text())["extensions"]
        blocker = next(iter(own["commands"].values()))["extension"]
        profile = "config/net.imput.helium/Default"
        self.put(f"{profile}/Extensions/vault/2_0/manifest.json", json.dumps({"action": {"default_popup": "vault.html"}}))
        self.put(f"{profile}/Extensions/vault/2_0/vault.html", '<link rel="stylesheet" href="look.css"><body>')
        self.put(f"{profile}/Extensions/vault/2_0/look.css", "html { min-height: 600px } html.small { min-height: 300px }")
        self.put(f"{profile}/Extensions/plain/1_0/manifest.json", "{}")
        extensions = {
            blocker: {"location": 5, "path": "/nowhere", "manifest": {"browser_action": {"default_popup": "blocker.html"}}},
            "vault": {"path": "vault/2_0"},
            "off": {"path": "vault/2_0", "disable_reasons": [1]},
            "plain": {"path": "plain/1_0"},
            "gone": {"path": "gone/1_0"},
            **own["settings"],
        }
        settings = self.put(f"{profile}/Preferences", json.dumps({"extensions": own | {"settings": extensions}}))
        pressed = self.root / "pressed"
        self.put("bin/qs", f'#!/bin/sh\necho "$@" >{pressed}\n', 0o755)

        def ask(question):
            data = json.dumps(question).encode()
            env = os.environ | {"XDG_CONFIG_HOME": str(self.root / "config"), "PATH": f"{self.root}/bin:{os.environ['PATH']}"}
            result = subprocess.run([str(tool), "chrome-extension://ours/"], input=struct.pack("=I", len(data)) + data,
                                    env=env, capture_output=True, check=True).stdout
            self.assertEqual(struct.unpack("=I", result[:4])[0], len(result) - 4)
            return json.loads(result[4:])

        blockers = {"id": blocker, "incognito": True, "key": True, "page": "blocker.html", "tall": False}
        vaults = {"id": "vault", "incognito": False, "key": False, "page": "vault.html", "tall": True}
        self.assertEqual(ask({}), [blockers, vaults])
        self.assertEqual(self.run_tool(tool, "keys", str(self.root / "config/net.imput.helium")).returncode, 0)
        self.assertEqual(ask({}), [blockers, vaults | {"key": True}])
        commands = json.loads(settings.read_text())["extensions"]["commands"]
        self.assertEqual(commands["linux:Alt+Shift+2"], {"command_name": "_execute_action", "extension": "vault", "global": False})
        ask({"press": "vault"})
        self.assertEqual(pressed.read_text(), "-c pond-shell ipc call deck keys 56 42 3\n")

    def test_the_home_button_shows_tabs(self):
        tool = REPO / "build/helium-icon.py"
        icon = runpy.run_path(str(tool))
        house, is_number = icon["HOUSE"], icon["is_number"]
        codes = {name: number for number, name in enumerate(sorted({part for part in house if not is_number(part)}))}
        house = b"".join(struct.pack("<f", float(part)) if is_number(part) else struct.pack("<I", codes[part]) for part in house)
        program = self.root / "program"
        program.write_bytes(b"before" + house + b"after")
        self.assertEqual(self.run_tool(tool, str(program)).returncode, 0)
        changed = program.read_bytes()
        self.assertEqual((len(changed), changed[:6], changed[-5:]), (len(house) + 11, b"before", b"after"))
        self.assertNotIn(house, changed)
        # Another house stays, and only a warning says so.
        self.assertIn("::warning::", self.run_tool(tool, str(program)).stdout)
        self.assertEqual(program.read_bytes(), changed)

    def test_the_menu_is_shorter_and_taller(self):
        """On the shape of the two functions, as the program itself is too large for here."""
        tool = REPO / "build/helium-menu.py"
        menu = runpy.run_path(str(tool))
        pack, put, jump = menu["pack"], menu["put"], menu["jump"]
        nothing, this, zero = pack(0xD503201F), pack(0xAA1303E0), pack(0x2A1F03E1)
        program = bytearray(nothing * 4)

        def call(function):
            program.extend(pack(0b100101 << 26 | (function - len(program)) // 4 & 0x3FFFFFF))

        def line(number):
            starts.append(len(program))
            call(0)
            program.extend(nothing * 3 + this + nothing + pack(put(number), put(7, 2)))
            call(4)

        starts = []
        for number in (34014, 34000, 40012, 40013, 35003):
            line(number)
        separator = len(program)
        program.extend(this + zero)
        call(8)
        for number in (40018, 40015):
            line(number)
        end = len(program)
        store = pack(0xB9002668)
        program.extend(pack(put(6, 8)) + nothing + store + b"".join(pack(put(number, 8)) + store for number in (12, 16, 17)))

        path = self.root / "program"
        path.write_bytes(program)
        self.assertNotIn("::warning::", self.run_tool(tool, str(path)).stdout)
        changed = bytearray(program)
        changed[starts[0]:starts[0] + 4] = jump(starts[0], starts[3])
        changed[separator:separator + 4] = jump(separator, end)
        changed[end:end + 4] = pack(put(11, 8))
        self.assertEqual(path.read_bytes(), changed)
        # Anything else stays, and only warnings say so.
        path.write_bytes(b"another program!")
        self.assertEqual(self.run_tool(tool, str(path)).stdout.count("::warning::"), 2)
        self.assertEqual(path.read_bytes(), b"another program!")

    def test_the_pages_are_grey(self):
        tool = REPO / "build/helium-pages.py"
        pages = runpy.run_path(str(tool))
        colors = "html { --md-background-color: blue; --md-toolbar-height: 1px; --md-toolbar-border: 0 }"
        first = "@font-face {} :root { --helium-blue-press: blue; --bg-gradient-start: blue }"
        parts = [[1, gzip.compress(colors.encode())], [2, b"a picture"], [5, gzip.compress(first.encode())]]
        aliases = struct.pack("<HH", 9, 1)
        pack = pages["write"](struct.pack("<IIHH", 5, 1, 3, 1), parts, aliases)
        path = self.root / "resources.pak"
        path.write_bytes(pack)
        self.assertNotIn("::warning::", self.run_tool(tool, str(path)).stdout)
        _, changed, same = pages["read"](path.read_bytes())
        self.assertEqual(([name for name, _ in changed], changed[1][1], same), ([1, 2, 5], b"a picture", aliases))
        self.assertIn("--color-sys-surface:#1c1c1e!important", gzip.decompress(changed[0][1]).decode())
        self.assertIn("#welcome-buttons", gzip.decompress(changed[2][1]).decode())
        for other in (b"no pack", pages["write"](struct.pack("<IIHH", 5, 1, 1, 0), parts[1:2], b"")):
            path.write_bytes(other)
            self.assertIn("::warning::", self.run_tool(tool, str(path)).stdout)
            self.assertEqual(path.read_bytes(), other)

    def test_one_grey(self):
        """niri only makes the exact color of Helium's theme see-through."""
        css = (REPO / "rootfs/usr/share/themes/ThorHelium/gtk-3.0/gtk.css").read_text()
        rule = re.search(r'glass-bars color="#(..)(..)(..)', (REPO / "desktop/install-pond.sh").read_text())
        grey = ",".join(str(int(part, 16)) for part in rule.groups())
        self.assertIn(f"window, .background, headerbar, headerbar.header-bar.titlebar, .titlebar, headerbar:backdrop {{ background: rgb({grey})", css)


class LayerTest(Case):
    def pack(self, *expected, **diff):
        self.put("diff.json", json.dumps(diff))
        return self.run_tool(LAYER, self.root / "c", self.root / "diff.json", self.root / "l.tar.gz", *expected)

    def test_packs_only_our_changes(self):
        self.put("c/usr/bin/tool", "x", 0o755)
        self.put("c/usr/lib/new/file", "y")
        self.put("c/run/junk", "z")
        result = self.pack(added=["/usr/bin/tool", "/usr/lib/new", "/usr/lib/new/file", "/run/junk"],
                           changed=["/usr", "/usr/bin", "/usr/lib", "/run"], deleted=["/tmp/x"])
        self.assertEqual(result.returncode, 0, result.stderr)
        with tarfile.open(self.root / "l.tar.gz") as tar:
            self.assertEqual(tar.getnames(), ["usr/bin/tool", "usr/lib/new", "usr/lib/new/file"])
            tool = tar.getmember("usr/bin/tool")
        self.assertEqual((tool.mode, tool.uid, tool.mtime), (0o755, 0, 0))

    def test_deletes_what_is_on_the_list(self):
        self.put("c/usr/bin/kept", "x")
        self.put("c/etc/kept", "x")
        gone = ["/usr/bin/app", "/usr/share/app", "/usr/share/app/data", "/etc/app.conf"]
        (self.root / "c/usr/share").mkdir()
        listed = self.put("deleted", "\n".join(gone) + "\n")
        result = self.pack(listed, added=[], changed=["/usr/bin", "/usr/share/rpm/rpmdb.sqlite"], deleted=gone)
        self.assertEqual(result.returncode, 0, result.stderr)
        with tarfile.open(self.root / "l.tar.gz") as tar:
            self.assertEqual(tar.getnames(), ["etc/.wh.app.conf", "usr/bin/.wh.app", "usr/share/.wh.app"])
        self.assertNotEqual(self.pack(listed, added=[], changed=[], deleted=["/usr/bin/bash"]).returncode, 0)

    def test_leaves_helium_to_its_own_layer(self):
        self.put("c/usr/bin/tool", "x")
        self.put("c/usr/lib/helium/helium", "y")
        self.pack(added=["/usr/bin/tool", "/usr/lib/helium", "/usr/lib/helium/helium"], changed=[], deleted=[])
        with tarfile.open(self.root / "l.tar.gz") as tar:
            self.assertEqual(tar.getnames(), ["usr/bin/tool"])

    def test_refuses_deletions_and_stray_changes(self):
        self.put("c/etc/passwd", "x")
        self.assertNotEqual(self.pack(added=[], changed=[], deleted=["/usr/bin/bash"]).returncode, 0)
        self.assertNotEqual(self.pack(added=[], changed=["/etc/passwd"], deleted=[]).returncode, 0)


class PowerKeyTest(Case):
    def setUp(self):
        super().setUp()
        for number, name in enumerate(("gpio-keys-lid", "pm8941_pwrkey", "pm8941_resin")):
            self.put(f"input/input{number}/name", name + "\n")
            self.put(f"input/input{number}/inhibited", "0\n")

    def hook(self, *args):
        result = self.run_tool(POWER_KEY, *args, THOR_INPUT_DIR=str(self.root / "input"))
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        return [(self.root / f"input/input{n}/inhibited").read_text().strip() for n in range(3)]

    def test_only_the_power_key_is_muted_while_asleep(self):
        self.assertEqual(self.hook("pre", "suspend"), ["0", "1", "0"])
        self.assertEqual(self.hook("post", "suspend"), ["0", "0", "0"])


class DockTest(Case):
    def setUp(self):
        super().setUp()
        self.put("lid", "closed")
        self.put("bin/systemctl", '#!/bin/bash\necho "$@" >>"$ROOT/asked"\n', 0o755)
        self.put("bin/systemd-inhibit", '#!/bin/bash\necho "$1" >>"$ROOT/held"\nexec "${@: -2}"\n', 0o755)
        # Each wait is one line of what happens meanwhile.
        self.put("bin/sleep", """#!/bin/bash
[[ -s "$ROOT/later" ]] || { echo "waits forever" >&2; kill "$PPID"; exit 1; }
source <(head -n 1 "$ROOT/later")
sed -i 1d "$ROOT/later"
""", 0o755)
        self.put("input-lib", 'armada_lid_closed() { [[ $(<"$ROOT/lid") == closed ]]; }\n')
        self.connect("DSI-1", "DSI-2", "Writeback-1")

    def connect(self, *names):
        for name in names:
            self.put(f"drm/card0-{name}/status", "connected\n")

    def docked(self):
        return self.run_tool(DOCKED, THOR_DRM=str(self.root / "drm")).returncode == 0

    def sleeps(self, *later):
        self.put("later", "".join(line + "\n" for line in later))
        result = self.run_tool(DOCK, ROOT=str(self.root), THOR_DRM=str(self.root / "drm"), THOR_DOCKED=str(DOCKED),
                               ARMADA_INPUT_LIB=str(self.root / "input-lib"), PATH=f"{self.root / 'bin'}:{os.environ['PATH']}",
                               THOR_HEADPHONES_DIR=str(self.root), THOR_LID_SCREENS=str(self.root / "bin/screens"))
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertEqual((self.root / "later").read_text(), "")
        return (self.root / "asked").exists()

    unplug = 'echo disconnected >"$ROOT/drm/card0-DP-1/status"'
    plug = 'echo connected >"$ROOT/drm/card0-DP-1/status"'

    def test_only_other_monitors_count(self):
        self.put("drm/card0-DP-1/status", "disconnected\n")
        self.assertFalse(self.docked())
        self.connect("DP-2")
        self.assertTrue(self.docked())

    def test_leaves_the_lid_alone_without_a_dock(self):
        self.assertFalse(self.sleeps())
        self.assertFalse((self.root / "held").exists())

    def test_sleeps_once_the_dock_is_gone(self):
        self.connect("DP-1")
        self.assertTrue(self.sleeps(":", self.unplug, ":"))
        self.assertEqual((self.root / "held").read_text(), "--what=handle-lid-switch\n")

    def test_headphones_keep_it_awake_without_the_dock(self):
        self.put("bin/screens", '#!/bin/bash\necho "$@" >"$ROOT/screens"\n', 0o755)
        self.put("connected", "")
        self.connect("DP-1")
        self.assertFalse(self.sleeps(self.unplug, ":"))
        self.assertEqual((self.root / "screens").read_text(), "off\n")

    def test_stays_awake_with_an_open_lid(self):
        self.connect("DP-1")
        self.put("lid", "open")
        self.assertFalse(self.sleeps(self.unplug, ":"))

    def test_a_monitor_that_comes_back(self):
        self.connect("DP-1")
        self.assertFalse(self.sleeps(self.unplug, self.plug, 'echo open >"$ROOT/lid"', self.unplug, ":"))


class HeadphonesTest(unittest.TestCase):
    """What happens to the Thor when Bluetooth devices come and go and the lid moves."""

    HEADPHONES = {"Connected": True, "UUIDs": ["0000110B-0000-1000-8000-00805f9b34fb", "0000110e-0000-1000-8000-00805f9b34fb"]}

    def setUp(self):
        self.done, self.closed, self.dock, self.timer = [], False, False, None
        self.keeper = runpy.run_path(str(HEADPHONES))["Keeper"](self)

    # What the keeper asks for.
    def hold(self):
        self.done.append("hold")
        return True

    def release(self):
        self.done.append("release")

    def later(self, _seconds, what):
        self.timer = what

    def cancel(self):
        self.timer = None

    def sleep(self):
        self.done.append("sleep")

    def lid_closed(self):
        return self.closed

    def docked(self):
        return self.dock

    def screens(self, state):
        self.done.append(state)

    def close(self, closed=True):
        self.closed = closed
        self.keeper.lid()

    def expect(self, *what):
        self.assertEqual(self.done, list(what))
        self.done.clear()

    def test_the_lid_only_turns_the_screens_off(self):
        self.keeper.device("a", self.HEADPHONES)
        self.expect("hold", "on")
        self.close()
        self.expect("off")
        self.close(False)
        self.expect("on")

    def test_sleeps_when_they_disconnect_in_a_closed_lid(self):
        self.keeper.device("a", self.HEADPHONES)
        self.close()
        self.done.clear()
        self.keeper.device("a", {"Connected": False})
        self.expect()
        self.timer()
        self.expect("sleep", "release")

    def test_a_short_break_changes_nothing(self):
        self.keeper.device("a", self.HEADPHONES)
        self.close()
        self.done.clear()
        self.keeper.forget()
        self.keeper.device("a", self.HEADPHONES)
        self.assertIsNone(self.timer)
        self.expect()

    def test_no_sleep_with_an_open_lid_or_on_a_dock(self):
        self.keeper.device("a", self.HEADPHONES)
        self.keeper.forget("a")
        self.timer()
        self.expect("hold", "on", "release")
        self.dock = True
        self.keeper.device("a", self.HEADPHONES)
        self.close()
        self.keeper.forget("a")
        self.timer()
        self.expect("hold", "on", "release")

    def test_other_devices_do_not_count(self):
        self.keeper.device("pad", {"Connected": True, "UUIDs": ["00001124-0000-1000-8000-00805f9b34fb"]})
        self.keeper.device("phone", {"Connected": True, "UUIDs": ["0000110a-0000-1000-8000-00805f9b34fb"]})
        self.keeper.device("away", {**self.HEADPHONES, "Connected": False})
        self.close()
        self.expect()

    def test_two_of_them(self):
        self.keeper.device("a", self.HEADPHONES)
        self.keeper.device("b", self.HEADPHONES)
        self.keeper.forget("a")
        self.assertIsNone(self.timer)
        self.expect("hold", "on")


class LidScreensTest(Case):
    def setUp(self):
        super().setUp()
        self.put("bin/niri", """#!/bin/bash
shift
case "$*" in
    "-j version") [[ $NIRI_SOCKET != *old* ]] ;;
    "-j outputs") cat "$ROOT/outputs" ;;
    *power-o*) echo "$*" >>"$ROOT/log"
        [[ $1 == output ]] || exit 0
        off=false; [[ $3 != power-off ]] || off=true
        jq --arg name "$2" --argjson off "$off" '.[$name].is_powered_off = $off' "$ROOT/outputs" >"$ROOT/new"
        mv "$ROOT/new" "$ROOT/outputs" ;;
esac
""", 0o755)
        self.put("bin/gamescopectl", '#!/bin/bash\necho "$GAMESCOPE_WAYLAND_DISPLAY $2" >>"$ROOT/log"\n', 0o755)
        self.put("bin/armada-rgb", '#!/bin/bash\necho "lights $1" >>"$ROOT/log"\n', 0o755)
        self.put("bin/device-env", "#!/bin/bash\necho ARMADA_PRIMARY_CONNECTOR=DSI-2 ARMADA_SECONDARY_CONNECTOR=DSI-1\n", 0o755)

    def outputs(self, **off):
        self.put("outputs", json.dumps({name.replace("_", "-"): {"name": name.replace("_", "-"), "logical": {}, "is_powered_off": dark}
                                        for name, dark in off.items()}))

    def turn(self, state):
        self.put("log", "")
        result = self.run_tool(LID_SCREENS, state, ROOT=str(self.root), THOR_HEADPHONES_DIR=str(self.root),
                               THOR_RUNTIMES=str(self.root / "user"), ARMADA_DEVICE_ENV=str(self.root / "bin/device-env"),
                               PATH=f"{self.root / 'bin'}:{os.environ['PATH']}")
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        return (self.root / "log").read_text().splitlines()

    def test_desktop(self):
        self.put("user/1000/niri.wayland-1.7.sock", "")
        self.put("user/1000/niri.old.6.sock", "")
        self.outputs(DSI_1=False, DSI_2=False, DP_1=False)
        self.assertEqual(self.turn("on"), [])
        self.assertEqual(self.turn("off"), ["output DSI-1 power-off", "output DSI-2 power-off", "lights sleep"])
        self.assertEqual(self.turn("off"), ["lights sleep"])
        self.assertEqual(self.turn("on"), ["action power-on-monitors", "output DSI-1 power-on", "output DSI-2 power-on", "lights wake"])
        self.assertEqual(self.turn("on"), [])

    def test_a_screen_that_was_off_stays_off(self):
        self.put("user/1000/niri.wayland-1.7.sock", "")
        self.outputs(DSI_1=True, DSI_2=False)
        self.turn("off")
        self.assertNotIn("output DSI-1 power-on", self.turn("on"))

    def test_game_mode(self):
        for name in ("gamescope-0", "gamescope-0.lock", "gamescope-1", "gamescope-0-ei"):
            self.put(f"user/1000/{name}", "")
        self.assertEqual(self.turn("off"), ["gamescope-0 1", "gamescope-1 1", "lights sleep"])
        self.assertEqual(self.turn("on"), ["gamescope-0 0", "gamescope-1 0", "lights wake"])


class SuspendTest(Case):
    def setUp(self):
        super().setUp()
        self.put("wakeup_count", "7\n")
        self.put("uptime", "812.34 3000.10\n")
        self.put("state", "closed")
        self.put("journal", "")
        # Each run of Armada's program records the armed count and takes its result from a list.
        self.put("bin/dispatch", """#!/bin/bash
cat "$ROOT/wakeup_count" >>"$ROOT/runs"
echo unarmed >"$ROOT/wakeup_count"
n=$(wc -l <"$ROOT/runs")
[[ ! -e "$ROOT/open-after" ]] || echo open >"$ROOT/state"
exit "$(sed -n "${n}p" "$ROOT/results")"
""", 0o755)
        self.put("bin/evtest", """#!/bin/bash
[[ $(cat "$ROOT/state") != closed ]] || exit 10
""", 0o755)
        self.put("bin/journalctl", '#!/bin/bash\ncat "$ROOT/journal"\n', 0o755)
        self.put("bin/device-env", '#!/bin/bash\necho "ARMADA_SUSPEND_MODE=${MODE:-s2idle}"\n', 0o755)
        self.put("input-lib", 'armada_lid_closed() { evtest; [[ $? -eq 10 ]]; }\n')

    def sleep(self, *results, **env):
        """Return the exit code and what the wake count held at each attempt."""
        self.put("results", "".join(f"{r}\n" for r in results))
        result = self.run_tool(SUSPEND, ROOT=str(self.root),
                               ARMADA_DEVICE_ENV=str(self.root / "bin/device-env"),
                               ARMADA_INPUT_LIB=str(self.root / "input-lib"),
                               THOR_DISPATCH=str(self.root / "bin/dispatch"),
                               THOR_WAKEUP_COUNT=str(self.root / "wakeup_count"),
                               THOR_UPTIME=str(self.root / "uptime"),
                               PATH=f"{self.root / 'bin'}:{os.environ['PATH']}", **env)
        runs = self.root / "runs"
        return result.returncode, runs.read_text().split() if runs.exists() else []

    def test_a_closed_lid_arms_the_kernel_to_stop_when_it_opens(self):
        self.assertEqual(self.sleep(0), (0, ["7"]))

    def test_stays_awake_when_the_lid_opened_on_the_way_to_sleep(self):
        self.put("open-after", "")
        self.assertEqual(self.sleep(1), (0, ["7"]))

    def test_sleeps_without_arming_when_something_else_stopped_it(self):
        self.assertEqual(self.sleep(1, 0), (0, ["7", "unarmed"]))

    def test_a_failure_that_remains_is_reported(self):
        self.assertEqual(self.sleep(1, 4), (4, ["7", "unarmed"]))

    def test_skips_sleep_when_the_lid_was_reopened_before_it_began(self):
        self.put("state", "open")
        self.put("journal", "Lid closed.\n")
        self.assertEqual(self.sleep(0), (0, []))

    def test_the_power_button_still_sleeps_right_after_opening_the_lid(self):
        self.put("state", "open")
        self.put("journal", "Lid closed.\nLid opened.\nPower key pressed short.\n")
        self.assertEqual(self.sleep(0)[0], 0)
        self.assertTrue((self.root / "runs").exists())

    def test_waits_for_startup_to_finish_with_the_lid_closed(self):
        self.put("uptime", "12.00 3.00\n")
        self.put("bin/sleep", '#!/bin/bash\necho "31.00 3.00" >"$ROOT/uptime"\necho slept >>"$ROOT/waited"\n', 0o755)
        self.assertEqual(self.sleep(0), (0, ["7"]))
        self.assertEqual((self.root / "waited").read_text(), "slept\n")

    def test_stays_awake_when_the_lid_opens_during_startup(self):
        self.put("uptime", "12.00 3.00\n")
        self.put("bin/sleep", '#!/bin/bash\necho open >"$ROOT/state"\n', 0o755)
        self.assertEqual(self.sleep(0), (0, []))

    def test_notices_the_lid_opening_while_it_arms(self):
        # The count then already includes that moment, so the kernel would not stop for it.
        self.put("journal", "Lid closed.\n")
        self.put("bin/cat", """#!/bin/bash
[[ "$1" != */wakeup_count ]] || echo open >"$ROOT/state"
exec /bin/cat "$@"
""", 0o755)
        self.assertEqual(self.sleep(0), (0, []))

    def test_tries_again_when_the_count_moved(self):
        # The kernel refuses an outdated count. Here, a full disk does.
        count = self.root / "wakeup_count"
        count.unlink()
        count.symlink_to("/dev/full")
        self.put("bin/cat", """#!/bin/bash
if [[ -L "$1" ]]; then
    echo 7
    [[ -e "$ROOT/refused" ]] && rm "$1"
    : >"$ROOT/refused"
else
    exec /bin/cat "$@"
fi
""", 0o755)
        self.assertEqual(self.sleep(0), (0, ["7"]))

    def test_the_power_button_still_sleeps_with_the_lid_open(self):
        self.put("state", "open")
        self.put("wakeup_count", "untouched\n")
        self.put("journal", "Lid opened.\n")
        self.assertEqual(self.sleep(0), (0, ["untouched"]))

    def test_leaves_fake_sleep_alone(self):
        self.put("state", "open")
        self.put("wakeup_count", "untouched\n")
        self.put("journal", "Lid closed.\nLid opened.\n")
        self.assertEqual(self.sleep(0, MODE="fake"), (0, ["untouched"]))

    def test_sleeps_when_the_wake_count_cannot_be_read(self):
        (self.root / "wakeup_count").unlink()
        self.assertEqual(self.sleep(0)[0], 0)


class TouchTest(Case):
    def swap(self, ours_works, compatible="focaltech,ft5452\0"):
        """Run the script on a made-up /sys where drivers are bound by a stand-in for the kernel."""
        panel = "devices/1-0038"
        self.put(f"{panel}/of_node/compatible", compatible)
        self.put(f"{panel}/input/input5/name", "bottom_touchscreen\n")
        for driver in ("edt_ft5x06", "thor-touch"):
            (self.root / "drivers" / driver).mkdir(parents=True)
        (self.root / panel / "driver").symlink_to(self.root / "drivers/edt_ft5x06")
        os.mkfifo(self.root / "drivers/edt_ft5x06/unbind")
        os.mkfifo(self.root / "drivers/edt_ft5x06/bind")
        self.put("kernel", f"""#!/bin/bash
            cd {self.root}/{panel}
            read -r name <../../drivers/edt_ft5x06/unbind
            echo "unbind $name" >>{self.root}/log
            rm -r input driver
            read -r name <../../drivers/edt_ft5x06/bind
            echo "bind $name" >>{self.root}/log
            mkdir -p input/input7
            """, 0o755)
        self.put("bin/modprobe", f"""#!/bin/bash
            echo "modprobe $*" >>{self.root}/log
            [[ $1 != -r ]] || exit 0
            # The panel has to be free by now.
            for _ in {{1..50}}; do [[ ! -e {self.root}/{panel}/driver ]] && break; sleep 0.02; done
            {"mkdir -p" if ours_works else ": "} {self.root}/{panel}/input/input6
            """, 0o755)
        kernel = subprocess.Popen([self.root / "kernel"])
        self.addCleanup(kernel.wait)
        self.addCleanup(kernel.kill)
        result = subprocess.run([TOUCH], env={"PATH": f"{self.root}/bin:{os.environ['PATH']}", "THOR_I2C": str(self.root)},
                                capture_output=True, text=True, timeout=20)
        log = self.root / "log"
        return result.returncode, log.read_text().splitlines() if log.exists() else []

    def test_ours_takes_over(self):
        self.assertEqual(self.swap(True), (0, ["unbind 1-0038", "modprobe thor-touch"]))

    def test_goes_back(self):
        self.assertEqual(self.swap(False), (0, ["unbind 1-0038", "modprobe thor-touch", "modprobe -r thor-touch",
                                                "bind 1-0038"]))

    def test_leaves_other_panels(self):
        self.assertEqual(self.swap(True, "focaltech,ft5426\0"), (0, []))


class ConvertersTest(Case):
    """A small device tree with the parts of the Thor's that the script reads."""

    FORCED = {"b": ("bob1", "bob2"), "e": ("smps4", "smps5"), "f": ("smps4",),
              "g": ("smps1", "smps2", "smps3", "smps4", "smps5", "smps6")}

    def tree(self, forced=FORCED, mode=3):
        strings = b"qcom,pmic-id\0regulator-name\0regulator-initial-mode\0"

        def name(text):
            return text.encode() + b"\0" + b"\0" * (-(len(text) + 1) % 4)

        def prop(key, value):
            return struct.pack(">3I", 3, len(value), strings.index(key.encode() + b"\0")) + \
                value + b"\0" * (-len(value) % 4)

        begin, end = struct.pack(">I", 1), struct.pack(">I", 2)
        body = begin + name("")
        for number, (pmic, rails) in enumerate(forced.items()):
            body += begin + name(f"regulators-{number}") + prop("qcom,pmic-id", pmic.encode() + b"\0")
            for rail in rails:
                body += begin + name(rail) + prop("regulator-name", b"rail\0") + \
                    prop("regulator-initial-mode", struct.pack(">I", mode)) + end
            # A linear regulator, which has a mode of its own to keep.
            body += begin + name("ldo1") + prop("regulator-initial-mode", struct.pack(">I", 3)) + end + end
        body += end + struct.pack(">I", 9)
        header = struct.pack(">10I", 0xD00DFEED, 56 + len(body) + len(strings), 56, 56 + len(body),
                             40, 17, 16, 0, len(strings), len(body))
        path = self.root / "thor.dtb"
        path.write_bytes(header + b"\0" * 16 + body + strings)
        return path

    def count(self, path):
        return path.read_bytes().count(struct.pack(">3I", 3, 4, 28))

    def test_frees_the_converters_android_leaves_alone(self):
        path = self.tree()
        size = path.stat().st_size
        self.assertEqual(self.count(path), 15)
        result = self.run_tool(CONVERTERS, path)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.split(), ["b/bob2", "e/smps4", "e/smps5", "f/smps4", "g/smps1",
                                                 "g/smps2", "g/smps3", "g/smps4", "g/smps5", "g/smps6"])
        # bob1 and the four linear regulators keep theirs.
        self.assertEqual(self.count(path), 5)
        self.assertEqual(path.stat().st_size, size)

    def refuses(self, path, message):
        before = path.read_bytes()
        result = self.run_tool(CONVERTERS, path)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(message, result.stderr)
        self.assertEqual(path.read_bytes(), before)

    def test_refuses_a_tree_where_a_converter_is_missing(self):
        self.refuses(self.tree({**self.FORCED, "f": ()}), "f/smps4")

    def test_refuses_a_tree_with_another_mode(self):
        self.refuses(self.tree(mode=2), "b/bob2")

    def test_refuses_something_that_is_not_a_device_tree(self):
        self.refuses(self.put("thor.dtb", "x" * 100), "not a device tree")


if __name__ == "__main__":
    unittest.main()
