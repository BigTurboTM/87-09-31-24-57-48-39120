#!/bin/bash
# Throwaway: this branch's setup in the published image.
set -euo pipefail
cp /repo/rootfs/usr/libexec/thor/android-setup /usr/libexec/thor/android-setup
curl -fsSL -o /usr/lib/waydroid/tools/helpers/http.py https://raw.githubusercontent.com/waydroid/waydroid/1.6.3/tools/helpers/http.py
python3 -I - <<'P'
import runpy, pathlib, py_compile
name = "usr/lib/waydroid/tools/helpers/http.py"; path = pathlib.Path("/") / name; text = path.read_text()
for old, new in runpy.run_path("/repo/build/patch-waydroid.py")["CHANGES"][name]:
    assert text.count(old) == 1, old
    text = text.replace(old, new)
path.write_text(text)
for o in (0, 1): py_compile.compile(str(path), dfile="/" + name, doraise=True, optimize=o, invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
P
