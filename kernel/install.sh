#!/bin/bash
# Put our kernel in place of Armada's. Runs inside the image, before customize.sh.
# The early boot image is made at the end of customize.sh.
# Usage: install.sh <dir holding armada-kernel-*.tar.zst> <file to write every deleted path to>
set -euo pipefail

die() { echo "ERROR: $*" >&2; exit 1; }

tarballs=("$1"/armada-kernel-*.tar.zst)
[[ ${#tarballs[@]} -eq 1 && -f ${tarballs[0]} ]] || die "expected one kernel, found: ${tarballs[*]}"
(cd "$1" && sha256sum -c --quiet "$(basename "${tarballs[0]}").sha256")

old=(/usr/lib/modules/*)
[[ ${#old[@]} -eq 1 && -f ${old[0]}/vmlinuz ]] || die "expected one kernel, found: ${old[*]}"
names() { find "$1" -name '*.ko*' -printf '%f\n' | sed 's/\.ko.*//' | sort; }
before=$(names "${old[0]}")
find "${old[0]}" | sort >"$2"
rm -r "${old[0]}"

tar --extract --zstd --no-same-owner -f "${tarballs[0]}" -C /usr/
new=(/usr/lib/modules/*)
[[ ${#new[@]} -eq 1 && ${new[0]} != "${old[0]}" && -s ${new[0]}/vmlinuz ]] || die "unexpected kernel: ${new[*]}"
depmod -a "$(basename "${new[0]}")"

# Without one of these, the boot image can't be written while updating.
while read -r name; do
    [[ -z $name || -f ${new[0]}/dtb/qcom/$name.dtb ]] || die "the kernel has no device tree for $name"
done </usr/lib/armada/supported-dtbs

gone=$(comm -23 <(echo "$before") <(names "${new[0]}"))
[[ -z $gone ]] || echo "Modules that this kernel doesn't have (or has built in):" $gone
echo "Installed $(basename "${new[0]}") in place of $(basename "${old[0]}")"
