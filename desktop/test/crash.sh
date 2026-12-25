#!/bin/bash
# The kernel calls this when a program in the test crashes. Writes down where.
# Usage: crash.sh <directory> <process> <name> <signal>, with the core dump as input
# Runs outside the container, which is seen through the process. The kernel waits.
out=$1/$3-$2 root=/proc/$2/root
mkdir -p "$1"
cat >"$out.core"
{
    echo "$3 ($2) got signal $4: $(tr '\0' ' ' <"/proc/$2/cmdline")"
    gdb -batch -iex "set sysroot $root" -iex 'set debuginfod enabled off' -ex 'set pagination off' \
        -ex 'bt 60' -ex 'echo All threads:\n' -ex 'thread apply all bt 25' "/proc/$2/exe" "$out.core" 2>/dev/null |
        grep -E '^(#|Thread|All)'
} >"$out.txt"
rm "$out.core"
