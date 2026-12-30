#!/bin/bash
# Builds the two apps that give Android's own prompts our look: build.sh BUILD-TOOLS FRAMEWORK.apk SYSTEMUI.apk INTER.ttf
# BUILD-TOOLS are Android's, version 35. The two apps come out of Waydroid's Android, see
# README.txt. Needs Java, zip and fonttools. The results are kept in the repository, as
# Android's build tools don't run on the processor that builds the image.
set -euo pipefail

tools=$(realpath "$1") framework=$(realpath "$2") systemui=$(realpath "$3") inter=$(realpath "$4")
cd "$(dirname "$0")"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

# Only the weights, in the shape for small text.
python3 -m fontTools.varLib.instancer -q -o "$work/inter.ttf" "$inter" opsz=14

# These can be changed only on Android's own partitions, so nothing depends on the key.
keytool -genkeypair -keystore "$work/key" -storepass android -alias key -keyalg RSA -validity 20000 \
    -dname CN=thor >/dev/null 2>&1

for part in android systemui; do
    mkdir -p "$work/$part"
    cp -r "$part/res" shared/font "$work/$part"
    mv "$work/$part/font" "$work/$part/res/font"
    cp "$work/inter.ttf" "$work/$part/res/font/thor_inter_file.ttf"
    # Android has a layout of its own for wide screens, which would win.
    if [[ $part == systemui ]]; then
        mkdir "$work/$part/res/layout-land"
        cp "$part/res/layout/auth_credential_password_view.xml" "$work/$part/res/layout-land"
    fi
    "$tools/aapt2" compile --dir "$work/$part/res" -o "$work/$part.zip"
    # Android asks an overlay for permission from version 29 on.
    "$tools/aapt2" link -I "$framework" --manifest "$part/AndroidManifest.xml" --no-resource-removal \
        --auto-add-overlay --min-sdk-version 28 --target-sdk-version 28 --version-code 1 --version-name 1 \
        -o "$work/$part.apk" "$work/$part.zip"
    # The hash of what it was made from, for tests/test_android_look.py.
    find "$part" shared -type f | LC_ALL=C sort | xargs sha256sum | sha256sum | cut -d' ' -f1 >"$work/sources"
    (cd "$work" && zip -qX "$part.apk" sources)
    "$tools/zipalign" -f 4 "$work/$part.apk" "$work/aligned.apk"
    "$tools/apksigner" sign --min-sdk-version 28 --ks "$work/key" --ks-pass pass:android --out "thor-look-$part.apk" "$work/aligned.apk"
    rm -f "thor-look-$part.apk.idsig"

    # A name that this Android doesn't have would change nothing, without an error.
    target=$framework
    [[ $part == android ]] || target=$systemui
    "$tools/aapt2" dump resources "$target" | sed -n 's/^    resource 0x[0-9a-f]* \([^ ]*\).*/\1/p' | sort >"$work/names"
    "$tools/aapt2" dump resources "thor-look-$part.apk" | sed -n 's/^    resource 0x[0-9a-f]* \([^ ]*\).*/\1/p' |
        grep -vi '/thor' | sort | comm -23 - "$work/names" >"$work/unknown"
    [[ ! -s $work/unknown ]] || { echo "Android has no:"; cat "$work/unknown"; exit 1; }
done
