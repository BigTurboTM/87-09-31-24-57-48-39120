#!/bin/bash
# Tries the app in Android's emulator: emulator.sh APP.apk PICTURES [app|shrink]
# The emulator has no root service, so the app has to offer its script. The script is then run as root. After that it gets
# such a service and a disk like a Thor's that has a Linux, and the app replaces that. APP.apk has to be built with
# X86=1 SOURCE=test/source.json HANDHELD=test/emulator.json. With "shrink" it only shrinks a storage in use with the helper,
# as the emulator's kernel is the Thor's but for the processor.
set -euo pipefail

apk=$1 pictures=$2 what=${3:-app}
app=io.github.bigturbotm.installer
export PATH=$ANDROID_HOME/platform-tools:$ANDROID_HOME/emulator:$ANDROID_HOME/cmdline-tools/latest/bin:$PATH
export ANDROID_AVD_HOME=${ANDROID_AVD_HOME:-$HOME/.android/avd}
mkdir -p "$pictures" "$ANDROID_AVD_HOME"
echo no | avdmanager create avd -n check -k "system-images;android-33;google_apis;x86_64" --force >/dev/null
# About the Thor's top screen.
printf 'hw.lcd.width=1920\nhw.lcd.height=1080\nhw.lcd.density=%s\nhw.initialOrientation=landscape\nhw.ramSize=4096\n' \
    "${DENSITY:-400}" >>"$ANDROID_AVD_HOME/check.avd/config.ini"
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
truncate -s 40G "$work/disk.img"
sgdisk -n1:2048:+8M -c1:misc -n2:0:+8M -c2:abl_a -n3:0:+8M -c3:abl_b -n4:0:0 -c4:userdata "$work/disk.img" >/dev/null
[[ $what == shrink ]] || sgdisk -d4 -n4:0:+3G -c4:userdata -n5:0:+16M -c5:ARMADA -n6:0:+64M -c6:ARMADA_BOOT -n7:0:0 \
    -c7:ARMADA_ROOT "$work/disk.img" >/dev/null
# Slow enough to try things during a download.
touch "$work/slow"
python3 "$here/serve.py" 8099 "$work" &
server=$!
emulator -avd check -sdcard "$work/disk.img" -no-window -no-audio -no-snapshot -no-boot-anim -gpu swiftshader_indirect -show-kernel \
    >"$pictures/emulator.log" 2>&1 &
trap 'adb emu kill >/dev/null 2>&1 || true; kill $server; rm -rf "$work"' EXIT
timeout 300 adb wait-for-device
timeout 300 bash -c 'until [[ $(adb shell getprop sys.boot_completed | tr -d "\r") == 1 ]]; do sleep 2; done'
adb root >/dev/null
adb wait-for-device
# Shared storage appears a little after the start.
timeout 120 bash -c 'until adb shell ls -d /sdcard/Download >/dev/null 2>&1; do sleep 2; done'
# Apps can save files there a little later still. Until then, the app would say that there is no space.
timeout 120 bash -c 'until adb shell content query --uri content://media/external_primary/downloads --projection _id 2>&1 |
    grep -qE "^(Row:|No result found)"; do sleep 2; done'
picture() { adb exec-out screencap -p >"$pictures/$1.png"; }
shown() {
    for _ in {1..30}; do
        adb shell uiautomator dump /data/local/tmp/ui.xml >/dev/null 2>&1 || true
        adb shell cat /data/local/tmp/ui.xml 2>/dev/null | grep -qF "$1" && return
        sleep 1
    done
    echo "FAIL: \"$1\" was not shown"
    picture failure
    adb shell cat /data/local/tmp/root.log 2>/dev/null | cut -c1-300 || true
    adb logcat -d | grep -E "AndroidRuntime: [A-Z ]*(EXC|java|at )|$app|Installer" | tail -40
    exit 1
}

# Presses on a word for a number of milliseconds.
press() {
    local at
    shown "$1"
    at=$(adb shell cat /data/local/tmp/ui.xml | tr '>' '\n' | grep -F "text=\"$1\"" | grep -oE 'bounds="[^"]*"' | grep -oE '[0-9]+' |
        paste -sd' ' | awk '{ print int(($1 + $3) / 2), int(($2 + $4) / 2) }')
    adb shell input swipe $at $at "${2:-50}"
}
in_front() { adb shell dumpsys activity activities | grep ResumedActivity | grep -q "$app"; }
stays() {
    adb shell input keyevent HOME
    sleep 3
    in_front || { echo "FAIL: Home left the installer"; picture failure; adb logcat -d | grep -E "Installer|LockTask" | tail -20; exit 1; }
}

# A busy emulator may only go there after the app was started again.
home() {
    adb shell input keyevent HOME
    timeout 30 bash -c 'until adb shell dumpsys activity activities | grep ResumedActivity | grep -qi launcher; do sleep 1; done'
}
link_disk() {
    adb shell 'mkdir -p /dev/block/by-name
    for disk in /sys/block/*; do
        [ "$(cat $disk/size)" = 83886080 ] || continue
        n=0
        for name in misc abl_a abl_b userdata; do n=$((n + 1)); ln -sf /dev/block/${disk##*/}$n /dev/block/by-name/$name; done
    done
    ls -l /dev/block/by-name'
}

adb install -r "$apk"
if [[ $what == shrink ]]; then
    link_disk
    # Android's own /data stays as it is outside of that shell.
    adb push "$here/shrink-again.sh" /dev/shrink-again.sh >/dev/null
    echo "panic_on_warn: $(adb shell cat /proc/sys/kernel/panic_on_warn), panic_on_oops: $(adb shell cat /proc/sys/kernel/panic_on_oops)"
    adb shell "cp \$(find /data/app -name libinstall.so) /dev/install; chmod 755 /dev/install
        unshare -m sh -c 'mount -o rprivate none / || mount -o private,rec none / || mount --make-rprivate /
            if grep -q shared: /proc/self/mountinfo; then echo FAIL: not private; exit 1; fi
            sh /dev/shrink-again.sh /dev/install 10 8 37000' 2>&1" | tee "$pictures/shrink.txt" ||
        { sleep 5; tail -60 "$pictures/emulator.log"; adb shell uptime; exit 1; }
    grep -q "^10: .*ok=1" "$pictures/shrink.txt"
    exit
fi
adb shell am start -W -n $app/.MainActivity
shown "One more step"
picture script
files=/data/media/0/Android/data/$app/files

echo "The script: $(adb shell cat /sdcard/Download/check.sh)"
adb shell sh /sdcard/Download/check.sh
adb shell cat $files/result.txt | tee "$pictures/answer.txt" | tr '|' '\n'
grep -q '|end=1' "$pictures/answer.txt"
home
adb shell am start -W -n $app/.MainActivity
shown "Not ready"
picture emulator

# The same screen as a Thor with our OS would show it, except for the model.
adb shell am force-stop $app
adb shell am start -W -n $app/.MainActivity
shown "One more step"
adb push "$here/thor-answer.txt" $files/result.txt >/dev/null
adb shell "chmod 666 $files/result.txt"
home
adb shell am start -W -n $app/.MainActivity
press "Debug"
shown "907 GB, gets erased"
picture debug

# Now with a root service like the one in AYN's firmware.
mkdir "$work/classes"
javac -nowarn --release 11 -cp "$ANDROID_HOME/platforms/android-34/android.jar" -d "$work/classes" "$here/FakeRoot.java" "$here/ThorService.java"
"$ANDROID_HOME/build-tools/35.0.0/d8" --min-api 30 --lib "$ANDROID_HOME/platforms/android-34/android.jar" \
    --output "$work/root.jar" $(find "$work/classes" -name '*.class')
adb push "$work/root.jar" /data/local/tmp/root.jar >/dev/null
adb shell setenforce 0
adb shell 'CLASSPATH=/data/local/tmp/root.jar nohup app_process / FakeRoot >/data/local/tmp/root.log 2>&1 &'
timeout 30 bash -c 'until adb shell cat /data/local/tmp/root.log | grep -q ready; do sleep 1; done'
link_disk
adb reverse tcp:8099 tcp:8099
adb shell am force-stop $app
adb shell am start -W -n $app/.MainActivity
shown "Ready to install"
picture ready
# A short press does nothing.
press "Hold to erase and install" 300
shown "Ready to install"
press "Hold to erase and install" 2500
shown "Downloading"
picture installing
stays
# It follows Android's dark mode at once, and goes on.
adb shell cmd uimode night yes >/dev/null
sleep 2
shown "Downloading"
picture installing-dark
stays
# Neither does a short press stop it.
press "Hold to stop" 300
shown "Downloading"
press "Hold to stop" 2500
shown "Install stopped"
picture stopped
# There is a way out now.
home
adb shell am start -W -n $app/.MainActivity
press "Continue"
shown "Ready to continue"
picture go-on
press "Hold to continue" 2500
shown "Downloading"
press "Hold to stop" 2500
shown "Install stopped"
rm "$work/slow"
# As after the helper restarted Android to make room: the install goes on without the app being opened.
adb shell "echo restart=yes >>/data/data/$app/files/install/install.properties; stop; setprop sys.boot_completed 0; start"
timeout 300 bash -c 'until [[ $(adb shell getprop sys.boot_completed | tr -d "\r") == 1 ]]; do sleep 1; done'
timeout 180 bash -c "until adb logcat -d -s Installer | grep -q 'commit answered.*ok=1'; do sleep 1; done" ||
    { echo "FAIL: the install did not go on by itself"; adb logcat -d | grep -E "$app|Installer" | tail -40; exit 1; }
# The app came to the front by itself too, and stays there.
shown "Installed"
stays
adb shell ls /sdcard/Download | tee "$pictures/downloads.txt"
grep -q " backup " "$pictures/downloads.txt"
# Android may close the app before anyone looks.
adb shell am force-stop $app
adb shell am start -W -n $app/.MainActivity
shown "Installed"
picture installed
# A second screen gets covered, also if it comes later.
adb shell settings put global overlay_display_devices 1240x1080/320
covered() {
    adb shell dumpsys window windows | awk -v app="package=$app" '/mDisplayId=/ { on = $1 } index($0, app) && on != "mDisplayId=0" { print on }' | grep .
}
timeout 30 bash -c "$(declare -f covered); app=$app; until covered; do sleep 1; done" ||
    { echo "FAIL: the second screen is not covered"; adb shell dumpsys window windows | grep -E "Window #|mDisplayId|package=" | tail -40; exit 1; }
picture both
adb shell cmd uimode night no >/dev/null
adb shell settings delete global overlay_display_devices
# Nothing restarts here, so what to do by hand has to follow.
press "Restart"
shown "Restarting…"
picture restarting
shown "Hold Volume Down while it starts"
shown "Go back up and use the power button to select Start"
picture by-hand
adb shell cat /data/local/tmp/root.log | cut -c1-200
adb logcat -d | grep -E "AndroidRuntime|$app.*(rror|xception)" | tail -20 || true

# What is on the disk now, read inside the emulator, which keeps changes in a file of its own.
disk=$(adb shell readlink /dev/block/by-name/userdata | tr -d '\r')
disk=${disk%4}
adb shell "sync; echo 3 >/proc/sys/vm/drop_caches; sgdisk --print $disk; sgdisk --verify $disk" | tee "$pictures/table.txt"
grep -q "No problems found" "$pictures/table.txt" || { echo "FAIL: the partition table is bad"; exit 1; }
at=$(sed -n 's/^ *5 *\([0-9]*\) .*/\1/p' "$pictures/table.txt")
at=$((at / 2048))
while read -r name size; do
    count=$(($(stat -c %s "$work/$name") >> 20))
    [[ $(adb shell "dd if=$disk bs=1048576 skip=$at count=$count 2>/dev/null | sha256sum") == "$(sha256sum <"$work/$name")"* ]] ||
        { echo "FAIL: $name is not what was written"; exit 1; }
    at=$((at + size))
done <<<$'ARMADA 4\nARMADA_BOOT 8\nARMADA_ROOT 0'
echo "All good."
