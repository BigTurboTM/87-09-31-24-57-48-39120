#!/bin/bash
# Tries the app in Android's emulator: emulator.sh APP.apk PICTURES
# The emulator has no root service, so the app has to offer its script. The script is then run as root.
set -euo pipefail

apk=$1 pictures=$2
app=io.github.bigturbotm.installer
export PATH=$ANDROID_HOME/platform-tools:$ANDROID_HOME/emulator:$ANDROID_HOME/cmdline-tools/latest/bin:$PATH
export ANDROID_AVD_HOME=${ANDROID_AVD_HOME:-$HOME/.android/avd}
mkdir -p "$pictures" "$ANDROID_AVD_HOME"
echo no | avdmanager create avd -n check -k "system-images;android-33;google_apis;x86_64" --force >/dev/null
# About the Thor's top screen.
printf 'hw.lcd.width=1920\nhw.lcd.height=1080\nhw.lcd.density=%s\nhw.initialOrientation=landscape\nhw.ramSize=4096\n' \
    "${DENSITY:-400}" >>"$ANDROID_AVD_HOME/check.avd/config.ini"
emulator -avd check -no-window -no-audio -no-snapshot -no-boot-anim -gpu swiftshader_indirect >"$pictures/emulator.log" 2>&1 &
trap 'adb emu kill >/dev/null 2>&1 || true' EXIT
timeout 300 adb wait-for-device
timeout 300 bash -c 'until [[ $(adb shell getprop sys.boot_completed | tr -d "\r") == 1 ]]; do sleep 2; done'
adb root >/dev/null
adb wait-for-device
# Shared storage appears a little after the start.
timeout 120 bash -c 'until adb shell ls -d /sdcard/Download >/dev/null 2>&1; do sleep 2; done'
picture() { adb exec-out screencap -p >"$pictures/$1.png"; }
shown() {
    for _ in {1..30}; do
        adb shell uiautomator dump /data/local/tmp/ui.xml >/dev/null 2>&1 || true
        adb shell cat /data/local/tmp/ui.xml 2>/dev/null | grep -qF "$1" && return
        sleep 1
    done
    echo "FAIL: \"$1\" was not shown"
    picture failure
    adb logcat -d | grep -E "AndroidRuntime|$app" | tail -40
    exit 1
}

adb install -r "$apk"
adb shell am start -W -n $app/.MainActivity
shown "One more step"
picture script
files=/data/media/0/Android/data/$app/files

echo "The script: $(adb shell cat /sdcard/Download/check-for-linux.sh)"
adb shell sh /sdcard/Download/check-for-linux.sh
adb shell cat $files/result.txt | tee "$pictures/answer.txt" | tr '|' '\n'
grep -q '|end=1' "$pictures/answer.txt"
adb shell input keyevent HOME
adb shell am start -W -n $app/.MainActivity
shown "Not ready for the install"
picture emulator

# The same screen as a Thor with our OS would show it, except for the model.
adb shell am force-stop $app
adb shell am start -W -n $app/.MainActivity
shown "One more step"
adb push "$(dirname "$0")/thor-answer.txt" $files/result.txt >/dev/null
adb shell "chmod 666 $files/result.txt"
adb shell input keyevent HOME
adb shell am start -W -n $app/.MainActivity
shown "It would be erased and replaced"
picture thor
