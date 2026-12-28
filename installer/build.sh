#!/bin/bash
# Builds the installer app: build.sh KEYSTORE OUT.apk
# Needs ANDROID_HOME with platform 34 and build tools 35.0.0, Java, and zig ("pip install ziglang") for the helper.
# The keystore's password is taken from KEYSTORE_PASSWORD.
set -euo pipefail

key=$(realpath "$1")
out=$(realpath -m "$2")
cd "$(dirname "$0")"
tools=$ANDROID_HOME/build-tools/35.0.0
android=$ANDROID_HOME/platforms/android-34/android.jar
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

# Android unpacks only files that are called lib*.so, so the helper program has to look like a library.
for target in arm64-v8a:aarch64 ${X86:+x86_64:x86_64}; do
    mkdir -p "$work/lib/${target%:*}"
    python3 -m ziglang cc -target "${target#*:}-linux-musl" -static -Os -s -Wall -Wextra -Werror \
        -o "$work/lib/${target%:*}/libcheck.so" helper/check.c
done

"$tools/aapt2" compile --dir app/res -o "$work/res.zip"
"$tools/aapt2" link -I "$android" --manifest app/AndroidManifest.xml --min-sdk-version 30 --target-sdk-version 34 \
    --version-code "${VERSION_CODE:-1}" --version-name "${VERSION_NAME:-check}" -o "$work/app.apk" "$work/res.zip"
mkdir "$work/classes"
javac -nowarn -Xlint:-options --release 11 -cp "$android" -d "$work/classes" $(find app/src -name '*.java')
"$tools/d8" --release --min-api 30 --lib "$android" --output "$work" $(find "$work/classes" -name '*.class')
(cd "$work" && zip -q app.apk classes.dex && zip -qr app.apk lib)
"$tools/zipalign" 4 "$work/app.apk" "$work/aligned.apk"
"$tools/apksigner" sign --ks "$key" --ks-pass env:KEYSTORE_PASSWORD --out "$out" "$work/aligned.apk"
rm -f "$out.idsig"
