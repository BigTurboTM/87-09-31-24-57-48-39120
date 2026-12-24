#!/bin/bash
# Refuse a module that would not load in place of the one Armada ships.
# Usage: verify-module.sh <armada's rsinput.ko> <our rsinput.ko>
set -euo pipefail
NM=${NM:-nm}
READELF=${READELF:-readelf}
old=$1 new=$2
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
[[ $fail -eq 0 ]] && echo "rsinput.ko matches Armada's kernel: $(modinfo -F vermagic "$new")"
exit "$fail"
