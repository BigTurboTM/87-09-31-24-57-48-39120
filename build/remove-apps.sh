#!/bin/bash
# Delete the apps in removed-apps.txt. Runs inside the image.
# Usage: remove-apps.sh <list> <file to write every deleted path to>
#
# Armada's record of installed packages is left as it was: it is one 100 MB file
# that would have to be downloaded again with every update (make-layer.py skips it).
set -euo pipefail

list=$1
deleted=$2

die() { echo "ERROR: $*" >&2; exit 1; }
files() { find /usr /etc -path /usr/share/rpm -prune -o -print | sort; }
# Links to nothing. Some are normal, as Armada has them too.
broken() { find /usr/lib/systemd /usr/bin /etc/systemd -xtype l | sort; }

work=$(mktemp -d)
files >"$work/files"
broken >"$work/broken"

packages=()
while read -r name; do
    [[ -n $name && $name != \#* ]] || continue
    if [[ $name == /* ]]; then
        [[ -e $name || -L $name ]] || { echo "::warning::Armada has no $name any more: check build/removed-apps.txt"; continue; }
        rm -r "$name"
    elif rpm -q "$name" >/dev/null; then
        packages+=("$name")
    else
        echo "::warning::Armada has no package $name any more: check build/removed-apps.txt"
    fi
done <"$list"

# This one's scripts would rebuild the SELinux policy in /etc.
if rpm -q waydroid-selinux >/dev/null; then
    rpm -e --test "${packages[@]}" || die "something we keep needs one of these packages"
    rpm -e --nodeps --noscripts --notriggers waydroid-selinux
    for i in "${!packages[@]}"; do [[ ${packages[i]} != waydroid-selinux ]] || unset "packages[$i]"; done
fi
rpm -e "${packages[@]}" || die "something we keep needs one of these packages"

files >"$work/files-now"
broken >"$work/broken-now"
comm -23 "$work/files" "$work/files-now" >"$deleted"
new=$(comm -13 "$work/broken" "$work/broken-now")
[[ -z $new ]] || die "these now point to something that was deleted: $new"
echo "Deleted $(wc -l <"$deleted") files and directories"
rm -r "$work"
