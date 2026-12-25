#!/bin/bash
# Refuse modules that would not load: a stick driver that can't replace the one
# Armada ships, or a touch driver that doesn't fit its kernel.
# Usage: verify-module.sh <armada's rsinput.ko> <our rsinput.ko> <our thor-touch.ko> <armada's vmlinuz>
set -euo pipefail
NM=${NM:-nm}
READELF=${READELF:-readelf}
old=$1 new=$2 touch=$3 kernel=$4
fail=0

undefined() { "$NM" -u "$1" | awk '{print $2}' | sort -u; }
# The size of struct module depends on the kernel config, so a mismatch means
# the module was built against a different kernel layout.
module_size() { "$READELF" -SW "$1" | awk '{sub(/^ *\[ *[0-9]+\] */, "")} $1 == ".gnu.linkonce.this_module" {print $5}'; }

for field in vermagic alias depends name; do
    a=$(modinfo -F "$field" "$old") b=$(modinfo -F "$field" "$new")
    if [[ $a != "$b" ]]; then
        echo "ERROR: $field differs: '$a' vs '$b'" >&2
        fail=1
    fi
done

extra=$(comm -13 <(undefined "$old") <(undefined "$new"))
if [[ -n $extra ]]; then
    echo "ERROR: needs symbols Armada's module does not use:" "$extra" >&2
    fail=1
fi

a=$(module_size "$old") b=$(module_size "$new")
if [[ -z $a || $a != "$b" ]]; then
    echo "ERROR: struct module size differs: '$a' vs '$b'" >&2
    fail=1
fi

# Every setting Armada's tools write must still be there.
missing=$(comm -23 <(modinfo -F parm "$old" | sort) <(modinfo -F parm "$new" | sort))
if [[ -n $missing ]]; then
    echo "ERROR: lost parameters: $missing" >&2
    fail=1
fi
for parm in curve_left curve_right curve_bypass; do
    modinfo -F parm "$new" | grep -q "^$parm:" || { echo "ERROR: $parm missing" >&2; fail=1; }
done

# The touch driver has nothing to compare with, but the kernel is the same.
[[ $(modinfo -F vermagic "$touch") == "$(modinfo -F vermagic "$old")" && $(module_size "$touch") == "$a" ]] ||
    { echo "ERROR: thor-touch.ko is for another kernel" >&2; fail=1; }
# The kernel keeps the names it gives to modules as text.
names=$({ gzip -dc "$kernel" 2>/dev/null || cat "$kernel"; } | tr '\0' '\n' | grep -axE '[A-Za-z_][A-Za-z0-9_]*' | sort -u)
# A name that another one ends with, like memset and __memset, is kept only once.
missing=$(comm -23 <(undefined "$touch") <(echo "$names") |
    while read -r name; do grep -q "$name\$" <<<"$names" || echo "$name"; done)
if [[ -n $missing ]]; then
    echo "ERROR: the kernel doesn't have what thor-touch.ko needs:" "$missing" >&2
    fail=1
fi
[[ $fail -eq 0 ]] && echo "rsinput.ko and thor-touch.ko match Armada's kernel: $(modinfo -F vermagic "$new")"
exit "$fail"
