#!/bin/bash
# Run the updater Steam uses, inside the finished image, with stand-ins for the
# programs that would touch a real system. Usage: updater-in-image.sh <image without tag>
set -euo pipefail

image=$1
updater=${ARMADA_UPDATE:-/usr/libexec/armada/armada-update}
picker=${ARMADA_PICKER:-/usr/bin/steamos-select-branch}
# Where Steam's channel picker keeps its choice.
choice=${ARMADA_CHOICE:-/var/lib/armada/update-channel}
fake=$(mktemp -d)
trap 'rm -rf "$fake" "$choice"' EXIT
mkdir -p "${choice%/*}"

program() { cat >"$fake/$1"; chmod +x "$fake/$1"; }
program rpm-ostree <<'END'
#!/bin/bash
[[ -n $BOOTED ]] || exit 1
printf '{"deployments": [{"container-image-reference": "%s"}]}\n' "$BOOTED"
END
program bootc <<'END'
#!/bin/bash
[[ $1 == status ]] && { echo '{"status": {"booted": {"image": {"imageDigest": "sha256:old"}}}}'; exit; }
echo "$*" >>"$CALLS"
END
program skopeo <<'END'
#!/bin/bash
echo "${!#}" >>"$CALLS"
echo '{"Digest": "sha256:new", "LayersData": [], "Labels": {"org.opencontainers.image.version": "new"}}'
END
program ostree <<'END'
#!/bin/bash
[[ $* == *min-free-space-size* ]] && echo 2GB
exit 0
END
program stat <<'END'
#!/bin/bash
echo "4096 99999999"
END

export CALLS=$fake/calls BOOTED
update() {
    : >"$CALLS"
    status=0
    PATH=$fake:$PATH bash "$updater" "$@" >"$fake/out" 2>"$fake/err" || status=$?
}
fail() { echo "FAIL $*"; cat "$CALLS" "$fake/out" "$fake/err"; exit 1; }

for chosen in "" stable beta testing; do
echo "$chosen" >"$choice"
for BOOTED in "ostree-unverified-registry:$image:stable" "ostree-image-signed:docker://$image:stable"; do
    update check
    [[ $status == 0 && $(<"$fake/out") == new ]] || fail "no update offered on $BOOTED"
    update
    [[ $status == 0 ]] || fail "update did not run on $BOOTED"
    grep -qE '^(switch|upgrade)' "$CALLS" || fail "nothing installed on $BOOTED"
    ! grep -vE "^(docker://$image:stable|switch --enforce-container-sigpolicy $image:stable .*|upgrade .*)$" "$CALLS" ||
        fail "asked for something else on $BOOTED"
done

# Not knowing what is running must not install anything. Armada's own updater
# installs Armada here once a channel has been picked.
BOOTED=
for mode in check ""; do
    update $mode
    [[ $status == 7 && ! -s $CALLS ]] || fail "did not stop without a known image"
done
done

# Steam shows and offers what this lists: the one channel we publish.
[[ $(bash "$picker" -l) == rel ]] || fail "the channel picker offers more than ours"
[[ $(PATH=$fake:$PATH bash "$picker" -c) == rel ]] || fail "the channel picker shows a channel we don't publish"
echo "Steam's updater only installs $image:stable"
