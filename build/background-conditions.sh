#!/bin/bash
# Give every unit in background.conf a condition, so it only starts after
# `thor-background on`. Usage: background-conditions.sh <list> <systemd directory>
set -euo pipefail

while IFS='|' read -r name units _; do
    name=${name// /}
    [[ -n $name && $name != \#* ]] || continue
    for unit in $units; do
        scope=system
        [[ $unit != user:* ]] || { scope=user; unit=${unit#user:}; }
        # Session autostart units are generated at login, so there is no file yet.
        if [[ $unit == app-*@autostart.service ]]; then
            entry=${unit#app-}
            source=${XDG_AUTOSTART:-/etc/xdg/autostart}/${entry%@autostart.service}.desktop
        else
            source=$2/$scope/$unit
        fi
        if [[ ! -e $source ]]; then
            echo "::warning::$name: Armada no longer has $unit"
            continue
        fi
        mkdir -p "$2/$scope/$unit.d"
        printf '[Unit]\nConditionPathExists=/etc/thor/background/%s\n' "$name" \
            >"$2/$scope/$unit.d/60-thor-background.conf"
    done
done <"$1"
