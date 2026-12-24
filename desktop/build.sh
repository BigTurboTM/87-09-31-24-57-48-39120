#!/bin/bash
# Build the desktop into a tree of files to add to Armada.
# Usage: build.sh <repo> <empty output directory> <niri|shell>
#
# niri is by far the slowest part and changes least, so it is built on its own.
# Runs in a throwaway container of the same Armada image the files are for, so
# everything is compiled against the libraries it will meet there.
set -euo pipefail

repo=$1
out=$2
part=$3
work=$(mktemp -d)
source "$repo/desktop/versions.env"

die() { echo "ERROR: $*" >&2; exit 1; }

fetch() { # <url> <commit> <directory>
    git init -q "$3"
    git -C "$3" fetch -q --depth 1 "$1" "$2"
    git -C "$3" checkout -q FETCH_HEAD
    [[ $(git -C "$3" rev-parse HEAD) == "$2" ]] || die "$1 is not at $2"
}

# --- Fedora's packages, unpacked instead of installed ---
# Installing them would pull newer versions of Armada's own packages into the
# layer. Anything that is already in the image must therefore not appear here.
unpack_packages() {
    local packages=(niri quickshell xwayland-satellite fastfetch)

    # Only needed by the on-screen keyboard, which newer Armada releases have.
    [[ -x /usr/bin/wheekboard ]] || packages+=(gnome-desktop3)
    mkdir "$work/rpms"
    dnf5 -yq download --resolve --setopt=install_weak_deps=False --destdir "$work/rpms" \
        --arch=aarch64 --arch=noarch --disable-repo='terra*' \
        "${packages[@]}"
    for rpm in "$work"/rpms/*.rpm; do
        name=$(rpm -qp --qf '%{name}' "$rpm")
        ! rpm -q "$name" >/dev/null || die "$name would replace Armada's own"
        echo "adding $(rpm -qp "$rpm")"
        rpm2archive -n - <"$rpm" | tar -x -C "$out" --exclude='./usr/share/doc' --exclude='./usr/share/man' \
            --exclude='./usr/lib/.build-id' --exclude='./etc' --exclude='./var'
    done
    # Desktop Mode is chosen by our own session file.
    rm -f "$out/usr/share/wayland-sessions/niri.desktop"
}
[[ $part != shell ]] || unpack_packages

# --- Build tools ---
# These may bring slightly newer libraries than the image has. check.sh makes
# sure that what we build still runs on the image's own.
dnf5 -yq install --setopt=install_weak_deps=False \
    cargo clang cmake gcc-c++ meson ninja-build git-core patch pkgconf-pkg-config binutils ImageMagick \
    qt6-qtbase-devel qt6-qtbase-private-devel qt6-qtdeclarative-devel kf6-networkmanager-qt-devel \
    wayland-devel wayland-protocols-devel \
    libinput-devel libseat-devel mesa-libgbm-devel pango-devel pipewire-devel libdisplay-info-devel \
    systemd-devel libxkbcommon-devel \
    glib2-devel gtk3-devel gnome-desktop3-devel libbsd-devel >"$work/dnf.log" 2>&1 ||
    { tail -50 "$work/dnf.log"; die "could not install the build tools"; }

# --- niri ---
build_niri() {
    fetch https://github.com/niri-wm/niri "$NIRI_COMMIT" "$work/niri"
    cd "$work/niri"
    patch -sp1 <"$repo/desktop/patches/niri.patch"
    NIRI_BUILD_VERSION_STRING="${NIRI_TAG#v} (Thor)" cargo build -q --release --locked
    mkdir -p "$out/usr/bin"
    strip -o "$out/usr/bin/niri" target/release/niri
}

# --- On-screen keyboard, until Armada ships it ---
build_wheekboard() {
    if [[ -x /usr/bin/wheekboard ]]; then
        echo "Armada has Wheekboard, using it"
        return
    fi
    cd "$work"
    curl -fsSL --retry 3 -o wheekboard.tar.gz \
        "https://gitlab.com/CalcProgrammer1/wheekboard/-/archive/$WHEEKBOARD_COMMIT/wheekboard-$WHEEKBOARD_COMMIT.tar.gz"
    echo "$WHEEKBOARD_SHA256  wheekboard.tar.gz" | sha256sum -c -
    tar -xf wheekboard.tar.gz
    meson setup --prefix=/usr --libdir=lib64 --buildtype=release wheekboard "wheekboard-$WHEEKBOARD_COMMIT" >/dev/null
    ninja -C wheekboard >/dev/null
    DESTDIR=$out meson install -C wheekboard --no-rebuild >/dev/null
}

# --- Pond ---
build_pond() {
    local pond=$out/usr/share/pond-interface qml=$out/usr/lib64/qt6/qml/Pond

    fetch https://github.com/bflycomputer/pond-interface "$POND_COMMIT" "$work/pond"
    cd "$work/pond"
    patch -sp1 <"$repo/desktop/patches/pond.patch"
    cp -r "$repo/desktop/deck" shell/deck

    # Each plugin finds its library beside it, wherever the two are copied.
    local options=(-DCMAKE_BUILD_TYPE=Release -DCMAKE_BUILD_WITH_INSTALL_RPATH=ON '-DCMAKE_INSTALL_RPATH=$ORIGIN')
    cmake -S . -B "$work/system" "${options[@]}" >/dev/null
    cmake --build "$work/system" -j"$(nproc)" >/dev/null
    cmake -S screenshot/native -B "$work/native" "${options[@]}" >/dev/null
    cmake --build "$work/native" -j"$(nproc)" >/dev/null

    # The Thor's screens are 1080 lines high, and every update downloads these.
    mogrify -resize '2560x1600>' -quality 88 -strip wallpaper/included/*.jpg

    mkdir -p "$pond/xdg/quickshell" "$qml/Screenshot"
    find . -name __pycache__ -prune -exec rm -r {} +
    cp -r shell screenshot wallpaper config "$pond/"
    ln -s ../../shell "$pond/xdg/quickshell/pond-shell"
    cp -r "$work/system/Pond/System" "$qml/System"
    cp -r wallpaper/desktop "$qml/Wallpaper"
    cp -r wallpaper/daylight "$qml/Daylight"
    cp -r screenshot/{qmldir,*.qml,assets,clipboard.py} "$qml/Screenshot/"
    cp -r "$work/native/Pond/Screenshot/Native" "$qml/Screenshot/Native"
    install -D -m 0644 LICENSE "$out/usr/share/licenses/pond-interface/LICENSE"
}

# --- Pond's font ---
fetch_font() {
    local base=https://raw.githubusercontent.com/google/fonts/$FONTS_COMMIT/ofl/onest

    mkdir -p "$out/usr/share/fonts/onest"
    curl -fsSL --retry 3 -o "$out/usr/share/fonts/onest/Onest.ttf" "$base/Onest%5Bwght%5D.ttf"
    echo "$ONEST_SHA256  $out/usr/share/fonts/onest/Onest.ttf" | sha256sum -c -
    curl -fsSL --retry 3 --create-dirs -o "$out/usr/share/licenses/onest/OFL.txt" "$base/OFL.txt"
}

case $part in
    niri) build_niri ;;
    shell) fetch_font; build_wheekboard; build_pond ;;
    *) die "unknown part: $part" ;;
esac
du -sh "$out"
