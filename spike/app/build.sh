#!/bin/bash
# Throwaway. Usage: build.sh OUT.apk, with Android's SDK.
set -euo pipefail
cd "$(dirname "$0")"
out=$1 tmp=$(mktemp -d)
tools=$(ls -d "$ANDROID_HOME"/build-tools/3[3-6]* | sort -V | tail -1); jar=$(ls -d "$ANDROID_HOME"/platforms/android-3[3-6]/android.jar | sort -V | tail -1)
"$tools/aapt2" link -o "$tmp/a.apk" -I "$jar" --manifest AndroidManifest.xml
javac -nowarn --release 11 -cp "$jar" -d "$tmp/classes" src/thor/check/*.java
"$tools/d8" --min-api 28 --lib "$jar" --output "$tmp" $(find "$tmp/classes" -name '*.class')
(cd "$tmp"; zip -q a.apk classes.dex)
"$tools/zipalign" -f 4 "$tmp/a.apk" "$out"
keytool -genkeypair -keystore "$tmp/k" -storepass android -keypass android -alias k -keyalg RSA -dname CN=k >/dev/null 2>&1
"$tools/apksigner" sign --ks "$tmp/k" --ks-pass pass:android "$out"
