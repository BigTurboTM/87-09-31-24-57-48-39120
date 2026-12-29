#!/bin/bash
# Builds the installer app: build.sh KEYSTORE OUT.apk
# Needs ANDROID_HOME with platform 34 and build tools 35.0.0, Java, and zig ("pip install ziglang") for the helper.
# The keystore's password is taken from KEYSTORE_PASSWORD. For the tests, X86=1 adds the emulator's processor, SOURCE is
# another source.json and HANDHELD one more handheld.
set -euo pipefail

key=$(realpath "$1")
out=$(realpath -m "$2")
cd "$(dirname "$0")"
tools=$ANDROID_HOME/build-tools/35.0.0
android=$ANDROID_HOME/platforms/android-34/android.jar
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

# Android unpacks only files that are called lib*.so, so the helper programs have to look like libraries.
for target in arm64-v8a:aarch64 ${X86:+x86_64:x86_64}; do
    mkdir -p "$work/lib/${target%:*}"
    for helper in check install; do
        python3 -m ziglang cc -target "${target#*:}-linux-musl" -static -O2 -s -Wall -Wextra -Werror \
            -o "$work/lib/${target%:*}/lib$helper.so" "helper/$helper.c"
    done
done

# The boot menu, OpenABL, as its makers publish it. Its source is at the same place.
openabl=1.3
curl -fsSL --retry 5 -o "$work/openabl.tar.gz" \
    "https://github.com/OpenHandheldCollective/OpenABL/releases/download/v$openabl/openabl-v$openabl.tar.gz"
mkdir "$work/openabl"
tar -xzf "$work/openabl.tar.gz" -C "$work/openabl" --strip-components=1
mkdir -p "$work/assets/boot-menu"
cp -r app/assets/. handhelds "${SOURCE:-source.json}" "$work/assets"
cp -r "$work"/openabl/LICENSE* "$work/assets/boot-menu"
[[ -z ${HANDHELD:-} ]] || cp "$HANDHELD" "$work/assets/handhelds"
for handheld in "$work"/assets/handhelds/*.json; do
    file=$(jq -er .boot_menu "$handheld")
    mkdir -p "$work/assets/boot-menu/${file%/*}"
    cp "$work/openabl/$file" "$work/assets/boot-menu/$file"
    echo "$(jq -er .boot_menu_sha256 "$handheld")  $work/assets/boot-menu/$file" | sha256sum -c --quiet
done

"$tools/aapt2" compile --dir app/res -o "$work/res.zip"
"$tools/aapt2" link -I "$android" --manifest app/AndroidManifest.xml --min-sdk-version 30 --target-sdk-version 34 \
    --version-code "${VERSION_CODE:-1}" --version-name "${VERSION_NAME:-test}" -A "$work/assets" -o "$work/app.apk" "$work/res.zip"
mkdir "$work/classes"
javac -nowarn -Xlint:-options --release 11 -cp "$android" -d "$work/classes" $(find app/src -name '*.java')
"$tools/d8" --release --min-api 30 --lib "$android" --output "$work" $(find "$work/classes" -name '*.class')
(cd "$work" && zip -q app.apk classes.dex && zip -qr app.apk lib)
"$tools/zipalign" 4 "$work/app.apk" "$work/aligned.apk"
"$tools/apksigner" sign --ks "$key" --ks-pass env:KEYSTORE_PASSWORD --out "$out" "$work/aligned.apk"
rm -f "$out.idsig"
