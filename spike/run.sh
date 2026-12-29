#!/bin/bash
# Throwaway: desktop/test/run.sh with a real Android in it.
set -euo pipefail
top=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d); cp -r "$top/desktop" "$top/rootfs" "$top/build" "$work/"
test=$work/desktop/test
cp "$top/spike/android.py" "$top/spike/android.sh" "$test/"
data=$(mktemp -d /var/tmp/wayXXXX); home=$(mktemp -d /var/tmp/homeXXXX); chmod 0755 "$data" "$home"
sed -i "s|--entrypoint /test/boot.sh|-v /lib/modules:/lib/modules:ro -v $work:/repo:ro -v $2:/way:ro -v $4:/built:ro -v $data:/var/lib/waydroid -v $home:/var/home/armada &|" "$test/run.sh"
sed -i '/^run \/test\/pad.sh/,$d' "$test/inside.sh"
echo 'source /test/android.sh' >>"$test/inside.sh"
grep -c /way "$test/run.sh"; tail -3 "$test/inside.sh"
exec "$test/run.sh" "$1" "$3"
