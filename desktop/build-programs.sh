#!/bin/bash
# Build the desktop's programs into a tree of files to add to Armada.
# Usage: build-programs.sh <repo> <empty output directory>
#
# Runs in a throwaway container of the same Armada image the files are for, so
# everything is compiled against the libraries it will meet there.
set -euo pipefail

repo=$1
out=$2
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
    local packages=(niri jemalloc xwayland-satellite fastfetch grim)

    # Only needed by the on-screen keyboard, which newer Armada releases have.
    [[ -x /usr/bin/wheekboard ]] || packages+=(gnome-desktop3)
    mkdir "$work/rpms"
    dnf5 -yq download --resolve --setopt=install_weak_deps=False --destdir "$work/rpms" \
        --arch=aarch64 --arch=noarch --disable-repo='terra*' \
        "${packages[@]}"
    # PyQt6 reads pictures for Pond's wallpaper settings and thor-art. It can ask for a
    # slightly newer Qt than the image has, so take it alone; check.sh tries it out.
    dnf5 -yq download --destdir "$work/rpms" --arch=aarch64 --disable-repo='terra*' \
        python3-pyqt6-base python3-pyqt6-sip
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
unpack_packages

# --- Build tools ---
# These may bring slightly newer libraries than the image has. check.sh makes
# sure that what we build still runs on the image's own.
install_tools() {
    # Fedora's servers sometimes stall. Another try usually finds a better one.
    timeout 240 dnf5 -yq install --setopt=install_weak_deps=False --setopt=minrate=200k --setopt=timeout=15 "$@" \
        >"$work/dnf.log" 2>&1
}
# Quickshell uses parts of Qt that may change with every release, so it has to
# be built with the image's own.
qt=$(rpm -q --qf '%{version} ' qt6-qtbase qt6-qtdeclarative)
mapfile -t qt_packages < <(rpm -qa --qf '%{name}\n' 'qt6-*' | sort -u)
dnf5 -yq versionlock add "${qt_packages[@]}" >/dev/null
tools=(
    cargo clang lld cmake gcc-c++ meson ninja-build git-core patch pkgconf-pkg-config binutils ImageMagick
    qt6-qtbase-devel qt6-qtbase-private-devel qt6-qtdeclarative-devel qt6-qtdeclarative-private-devel
    qt6-qtshadertools-devel qt6-qtsvg-devel qt6-qtwayland-devel spirv-tools kf6-networkmanager-qt-devel
    cli11-devel jemalloc-devel libdrm-devel libxcb-devel pam-devel vulkan-headers
    wayland-devel wayland-protocols-devel
    libinput-devel libseat-devel mesa-libgbm-devel pango-devel pipewire-devel libdisplay-info-devel
    systemd-devel libxkbcommon-devel
    glib2-devel gtk3-devel gnome-desktop3-devel libbsd-devel
)
install_tools "${tools[@]}" || install_tools "${tools[@]}" || install_tools "${tools[@]}" ||
    { tail -50 "$work/dnf.log"; die "could not install the build tools"; }
[[ $(rpm -q --qf '%{version} ' qt6-qtbase qt6-qtdeclarative) == "$qt" ]] ||
    die "the build tools replaced Armada's Qt ($qt), so Quickshell would not fit"

# --- Quickshell, which runs Pond's shell ---
build_quickshell() {
    fetch https://github.com/quickshell-mirror/quickshell "$QUICKSHELL_COMMIT" "$work/quickshell"
    patch -sp1 -d "$work/quickshell" <"$repo/desktop/patches/quickshell.patch"
    cmake -G Ninja -S "$work/quickshell" -B "$work/qs" -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr \
        -DDISTRIBUTOR="Thor" -DGIT_REVISION="$QUICKSHELL_COMMIT" -DINSTALL_QML_PREFIX=lib64/qt6/qml \
        -DCRASH_HANDLER=OFF -DSERVICE_POLKIT=OFF -DHYPRLAND=OFF -DI3=OFF >"$work/qs.log" 2>&1 &&
        ninja -C "$work/qs" >>"$work/qs.log" 2>&1 || { tail -50 "$work/qs.log"; die "Quickshell did not build"; }
    DESTDIR=$out cmake --install "$work/qs" --strip >/dev/null
    install -D -m 0644 "$work/quickshell/LICENSE" "$out/usr/share/licenses/quickshell/LICENSE"
}

# --- niri ---
build_niri() {
    fetch https://github.com/niri-wm/niri "$NIRI_COMMIT" "$work/niri"
    cd "$work/niri"
    cat "$repo"/desktop/patches/{niri,niri-glass,niri-android,niri-prompt,niri-cursor,niri-tap,niri-dock,niri-touch,niri-fingers,niri-slots}.patch | patch -sp1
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
    # Meson leaves this out, and then newer versions of its libraries are picked, or none if one was withdrawn.
    cp "wheekboard-$WHEEKBOARD_COMMIT/Cargo.lock" wheekboard/
    ninja -C wheekboard >/dev/null
    DESTDIR=$out meson install -C wheekboard --no-rebuild >/dev/null
}

# --- kitty, Pond's terminal ---
add_kitty() {
    local app=$out/usr/lib/kitty.app

    curl -fsSL --retry 3 -o "$work/kitty.txz" \
        "https://github.com/kovidgoyal/kitty/releases/download/v$KITTY_VERSION/kitty-$KITTY_VERSION-arm64.txz"
    echo "$KITTY_SHA256  $work/kitty.txz" | sha256sum -c -
    mkdir -p "$app" "$out"/usr/share/{applications,icons,terminfo/x}
    tar -xJf "$work/kitty.txz" --no-same-owner -C "$app"
    # Every update downloads this. The compiler is only for custom shaders.
    rm -r "$app"/bin/slangc "$app"/lib/libslang* "$app"/share/{doc,man}
    ln -s ../lib/kitty.app/bin/kitty ../lib/kitty.app/bin/kitten "$out/usr/bin/"
    # Not kitty-open.desktop, which offers to open folders, pictures and text.
    cp "$app/share/applications/kitty.desktop" "$out/usr/share/applications/"
    cp -r "$app/share/icons/hicolor" "$out/usr/share/icons/"
    # For programs started with sudo, which don't get kitty's own.
    cp "$app/share/terminfo/x/xterm-kitty" "$out/usr/share/terminfo/x/"
}

# --- Pond's two plugins and its pictures ---
# The rest of Pond isn't compiled: install-pond.sh adds it.
build_pond() {
    local qml=$out/usr/lib64/qt6/qml/Pond
    # Each plugin finds its library beside it.
    local options=(-DCMAKE_BUILD_TYPE=Release -DCMAKE_BUILD_WITH_INSTALL_RPATH=ON)

    fetch https://github.com/bflycomputer/pond-interface "$POND_COMMIT" "$work/pond"
    cd "$work/pond"
    # It asks for a newer Qt than Fedora 44 has, but doesn't use anything of it.
    sed -i 's/find_package(Qt6 6\.12 /find_package(Qt6 6.11 /' CMakeLists.txt
    cmake -S . -B "$work/system" "${options[@]}" >/dev/null
    cmake --build "$work/system" -j"$(nproc)" >/dev/null
    cmake -S screenshot/native -B "$work/native" "${options[@]}" >/dev/null
    cmake --build "$work/native" -j"$(nproc)" >/dev/null
    mkdir -p "$qml/Screenshot"
    cp -r "$work/system/Pond/System" "$qml/System"
    cp -r "$work/native/Pond/Screenshot/Native" "$qml/Screenshot/Native"
    find "$work/system" -maxdepth 1 -name 'libpond_system.so*' -exec cp -a -t "$qml/System" {} +
    find "$work/native" -maxdepth 1 -name 'libpond_screenshot_drag.so*' -exec cp -a -t "$qml/Screenshot/Native" {} +

    # The Thor's screens are 1080 lines high, and every update downloads these.
    mkdir -p "$out/usr/share/pond-interface/wallpaper/included"
    for picture in wallpaper/included/*.jpg; do
        magick "$picture" -resize '2560x1600>' -quality 88 -strip \
            "$out/usr/share/pond-interface/wallpaper/included/${picture##*/}"
    done
}

# --- The keyboard and trackpad ---
build_input() {
    local qml=$out/usr/lib64/qt6/qml/Thor

    cmake -S "$repo/desktop/input" -B "$work/input" -DCMAKE_BUILD_TYPE=Release -DCMAKE_BUILD_WITH_INSTALL_RPATH=ON >/dev/null
    cmake --build "$work/input" -j"$(nproc)" >/dev/null
    local test
    for test in pad_test area_test gamepad_test touches_test; do
        QT_QPA_PLATFORM=offscreen "$work/input/$test" >"$work/pad.log" 2>&1 || { cat "$work/pad.log"; die "the keyboard's tests failed"; }
    done
    mkdir -p "$qml"
    cp -r "$work/input/Thor/Input" "$qml/Input"
    find "$work/input" -maxdepth 1 -name 'libthor_input.so*' -exec cp -a -t "$qml/Input" {} +
}

# --- The file picker's list of files, and its place in the desktop portal ---
build_files() {
    local qml=$out/usr/lib64/qt6/qml/Thor

    cmake -S "$repo/desktop/files" -B "$work/files" -DCMAKE_BUILD_TYPE=Release -DCMAKE_BUILD_WITH_INSTALL_RPATH=ON >/dev/null
    cmake --build "$work/files" -j"$(nproc)" >/dev/null
    QT_QPA_PLATFORM=offscreen "$work/files/files_test" >"$work/files.log" 2>&1 || { cat "$work/files.log"; die "the file picker's tests failed"; }
    mkdir -p "$qml"
    cp -r "$work/files/Thor/Files" "$qml/Files"
    find "$work/files" -maxdepth 1 -name 'libthor_files.so*' -exec cp -a -t "$qml/Files" {} +
}

# --- Android's own prompts ---
build_android() {
    mkdir -p "$out/usr/share/thor"
    "$repo/desktop/android/build.sh" "$out/usr/share/thor/android-prompts.so"
}

# --- Pond's fonts ---
fetch_font() { # <file in Google Fonts' ofl directory> <checksum> <name to save as>
    local base=https://raw.githubusercontent.com/google/fonts/$FONTS_COMMIT/ofl family=${1%%/*}

    mkdir -p "$out"/usr/share/{fonts,licenses}/pond/"$family"
    curl -fsSL --retry 3 -o "$out/usr/share/fonts/pond/$family/$3" "$base/$1"
    echo "$2  $out/usr/share/fonts/pond/$family/$3" | sha256sum -c -
    curl -fsSL --retry 3 -o "$out/usr/share/licenses/pond/$family/OFL.txt" "$base/$family/OFL.txt"
}

fetch_fonts() {
    fetch_font 'inter/Inter%5Bopsz,wght%5D.ttf' "$INTER_SHA256" Inter.ttf
    # Pond's other themes.
    fetch_font 'onest/Onest%5Bwght%5D.ttf' "$ONEST_SHA256" Onest.ttf
    # The clock, and the narrow sidebar.
    fetch_font 'adventpro/AdventPro%5Bwdth,wght%5D.ttf' "$ADVENT_PRO_SHA256" AdventPro.ttf
    fetch_font ibmplexmono/IBMPlexMono-Regular.ttf "$PLEX_MONO_SHA256" IBMPlexMono-Regular.ttf
    fetch_font ibmplexmono/IBMPlexMono-Medium.ttf "$PLEX_MONO_MEDIUM_SHA256" IBMPlexMono-Medium.ttf
    # The terminal.
    fetch_font libertinusmono/LibertinusMono-Regular.ttf "$LIBERTINUS_MONO_SHA256" LibertinusMono-Regular.ttf
}

fetch_fonts
add_kitty
build_wheekboard
build_pond
build_input
build_files
build_android
build_quickshell
build_niri
# Everything here is for everyone to read, whatever made it.
chmod -R a+rX "$out"
du -sh "$out"
