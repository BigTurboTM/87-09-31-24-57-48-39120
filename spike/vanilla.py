#!/usr/bin/python3
"""Throwaway: Android apps on the Pond desktop."""
import sys
sys.path.insert(0, "/spike")
from common import *

READY = pathlib.Path("/run/thor-android/ready")
GAMEPAD = pathlib.Path("/run/thor-android/no-gamepad")
window = lambda pkg: next((w for w in d.windows() if w["app_id"] == f"waydroid.{pkg}"), None)


def timeline(pkg, seconds=8):
    """What a window looks like while it opens."""
    began = time.time(); shots = []
    while time.time() < began + seconds:
        if window(pkg):
            shots.append((time.time() - began, subprocess.run(["grim", "-c", "-s", "0.3", "-t", "jpeg", "-q", "50", "-o", d.TOP, "-"], capture_output=True).stdout))
        else:
            time.sleep(0.05)
    last = None
    for when, shot in shots[::3][:6]:
        print(f"PICTURE opening-{when:.1f} {base64.b64encode(shot).decode()}", flush=True)


def shots(name, seconds=1.2):
    began = time.time(); all = []
    while time.time() < began + seconds:
        all.append((time.time() - began, subprocess.run(["grim", "-c", "-s", "0.3", "-t", "jpeg", "-q", "50", "-o", d.TOP, "-"], capture_output=True).stdout))
    for when, shot in all[:8]:
        print(f"PICTURE {name}-{when:.2f} {base64.b64encode(shot).decode()}", flush=True)


def main():
    begin()
    sh("thor-android"); sh("ls -la ~/.local/share/applications; systemctl --user is-active thor-android graphical-session.target")
    began = time.time()
    sh("sed 's/{1..60}/1/' /usr/bin/thor-android >/tmp/setup; yes '' | timeout 60 bash /tmp/setup setup 2>&1 | tail -30", 200)
    if not d.wait("Android is ready", READY.exists, 40):
        sh("waydroid status"); android("getprop | grep -E 'boot|init.svc' | head -60"); android("logcat -d -b all -t 4000 | grep -E ' [EF] |FATAL|died|exited|crash' | tail -80")
    print(f"      after {time.time() - began:.0f} s")
    if not READY.exists():
        sh("waydroid status"); android("getprop | grep -E 'boot|init.svc' | head -60"); android("logcat -d -b all -t 4000 | grep -E ' [EF] |FATAL|died|exited|crash' | tail -80")
        return
    sh("sudo cat /usr/libexec/armada/waydroid-input-setup"); sh("thor-android; systemctl is-active thor-android-windows waydroid-container armada-waydroid-input; ls /run/thor-android")
    android("wm size"); android("wm density"); android("getprop | grep -E 'waydroid|lcd_density' | grep -v product")
    time.sleep(15)
    sh("waydroid app install /var/home/armada/fdroid.apk", 120)
    d.wait("the app is in the list", lambda: (d.HOME / ".local/share/applications/waydroid.org.fdroid.fdroid.desktop").exists(), 60)
    time.sleep(2)
    d.shell("deck", "open"); picture("app-list"); d.shell("deck", "close")
    android("cmd overlay list com.android.systemui")
    print("# open")
    subprocess.Popen(["thor-android", "open", "com.android.settings"])
    timeline("com.android.settings"); picture("settings"); tasks()
    subprocess.Popen(["thor-android", "open", "com.android.calculator2"])
    d.wait("the calculator opens", lambda: window("com.android.calculator2")); time.sleep(4); picture("calculator"); tasks()
    print("# touch and keys")
    android("ls -l /dev/input; getprop | grep waydroid")
    def look(what):
        print("--", what)
        android("dumpsys window | grep -E 'mCurrentFocus|mFocusedApp|mTopFocused'")
        android("dumpsys input | sed -n '/RecentQueue/,/PendingEvent/p' | grep -E 'Motion|Key' | tail -6 | cut -c1-330")
    android("dumpsys input | sed -n '/Event Hub State/,/Input Dispatcher State/p' | grep -vE 'Classes|Identifier|KeyLayout|KeyChar|Configuration|Descriptor' | head -150")
    android("getprop | grep log.tag")
    android("dumpsys input | grep -E '^ *[0-9-]+: ' | cut -c1-900 | head -9")
    look("before")
    android("logcat -c")
    d.touch("top", 0.35, 0.68); time.sleep(2); picture("tap-calculator"); look("tap")
    android("logcat -d -v brief | grep -i input | cut -c1-500 | tail -60")
    android("logcat -c"); android("input tap 600 800"); picture("injected-tap")
    android("logcat -d -v brief | grep -i input | cut -c1-500 | tail -40")
    for letter in "sound": d.touch("bottom", *d.KEYS[letter], pause=0.3)
    look("letters")
    sh("thor-android open com.android.settings"); time.sleep(2); look("settings in front")
    d.touch("top", 0.45, 0.45); time.sleep(4); picture("tap-search"); look("tap")
    for letter in "sound": d.touch("bottom", *d.KEYS[letter], pause=0.3)
    time.sleep(3); picture("tap-typed"); look("letters")
    android("logcat -d -b all | grep -iE 'inputflinger|hwcomposer|EventHub|InputReader|wl_touch|pipe' | tail -60")
    sh("niri msg action close-window"); time.sleep(3)
    subprocess.Popen(["thor-android", "open", "com.android.settings"]); time.sleep(4)
    sh("thor-android open com.android.calculator2"); time.sleep(1)
    android("cmd overlay disable --user 0 com.android.shell:ThorTitleBar"); time.sleep(3)
    for one in d.windows(): sh(f"niri msg action close-window --id {one['id']}")
    time.sleep(3)
    subprocess.Popen(["thor-android", "open", "com.android.calculator2"]); time.sleep(6)
    d.touch("top", 0.35, 0.68); d.touch("top", 0.35, 0.5); picture("tap-with-caption")
    android("cmd overlay enable --user 0 com.android.shell:ThorTitleBar"); time.sleep(3)
    for one in d.windows(): sh(f"niri msg action close-window --id {one['id']}")
    time.sleep(3)
    subprocess.Popen(["thor-android", "open", "com.android.settings"]); time.sleep(4)
    sh("thor-android open com.android.calculator2"); time.sleep(1)
    print("# half")
    sh("niri msg action set-column-width 50%"); shots("shrinks"); picture("calculator-half"); tasks()
    sh("niri msg action focus-column-left; niri msg action set-column-width 50%"); time.sleep(1); picture("both-half"); tasks()
    print("# touch the right one, then the left one")
    d.touch("top", 0.8, 0.9); time.sleep(2); picture("touch-right")
    d.touch("top", 0.35, 0.72); time.sleep(3); picture("touch-left")
    sh("niri msg action set-column-width 100%; niri msg action focus-column-right; niri msg action set-column-width 100%"); shots("grows"); picture("calculator-full"); tasks()
    print("# focus")
    sh("time thor-android open com.android.settings"); time.sleep(1)
    d.wait("opening it again focuses it", lambda: window("com.android.settings")["is_focused"], 5)
    print("# fullscreen")
    print("      gamepad withheld:", GAMEPAD.exists())
    sh(f"niri msg action fullscreen-window --id {window('com.android.settings')['id']}"); shots("goes-full"); picture("fullscreen"); tasks()
    print("      gamepad withheld:", GAMEPAD.exists())
    sh(f"niri msg action fullscreen-window --id {window('com.android.settings')['id']}"); picture("not-fullscreen"); tasks()
    print("      gamepad withheld:", GAMEPAD.exists())
    print("# keyboard")
    android("settings get secure show_ime_with_hard_keyboard")
    d.touch("top", 0.55, 0.45); time.sleep(5); picture("search")
    if not any("InputMethod" in w["app_id"] for w in d.windows()):
        for letter in "sound": d.touch("bottom", *d.KEYS[letter], pause=0.3)
        time.sleep(4); picture("typed")
    android("dumpsys input_method | grep -E 'mInputShown|mHardKeyboard|mShowRequested' | head"); android("dumpsys input | grep -E '^ *[0-9-]+: ' | head -20")
    print("# notifications")
    log = open("/results/notify", "w")
    subprocess.Popen(["dbus-monitor", "--session", "interface='org.freedesktop.Notifications'"], stdout=log)
    for one in d.windows(): sh(f"niri msg action close-window --id {one['id']}")
    time.sleep(3); show()
    cpu(60, "awake, no app open")
    time.sleep(20)
    def post(name, text):
        sh(f"sudo lxc-attach -P /var/lib/waydroid/lxc -n waydroid --clear-env -u 2000 -g 2000 -- /system/bin/cmd notification post -t 'Message {name}' {name} '{text}'")
    sh("waydroid status")
    post("idle", "After more than a minute"); print("      island:", island()); picture("note-idle")
    sh("pkill -x 'qs|quickshell'"); time.sleep(15)
    post("restarted", "After our shell restarted"); print("      island:", island()); picture("note-restarted")
    text = pathlib.Path("/results/notify").read_text()
    print("NOTIFY", [l.strip() for l in text.splitlines() if l.strip().startswith("string") or "member=" in l][-60:])
    sh("free -m")
    print("# sleep hook")
    sh("grep . /sys/class/rtc/rtc*/device/power/wakeup")
    print("# off, open, stop")
    sh("thor-android off"); sh("systemctl is-active thor-android-windows waydroid-container; ls /run/thor-android; pgrep -c -f lxc-start")
    began = time.time(); sh("thor-android open com.android.calculator2", 120)
    d.wait("it opens from cold", lambda: window("com.android.calculator2"), 30); print(f"      after {time.time() - began:.0f} s")
    picture("cold")
    sh("niri msg action quit --skip-confirmation"); time.sleep(12)
    sh("systemctl --user is-active thor-android graphical-session.target; systemctl is-active thor-android-windows waydroid-container; pgrep -a lxc; findmnt -rno TARGET | grep waydroid; free -m")


main()
