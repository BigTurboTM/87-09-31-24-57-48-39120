#!/bin/bash
# Set a name and a PIN in our image, and use it for sudo and SSH. Runs inside a
# throwaway container of it: it changes the system.
set -euo pipefail

account=/usr/libexec/thor/account
work=$(mktemp -d)
failed=0

expect() {
    local what=$1
    shift
    if "$@"; then echo "ok    $what"; else echo "FAIL  $what"; failed=1; fi
}
answers() { [[ $(echo "$2" | "$account" || true) == "$1" ]]; }
: >"$work/log"
# Whether sudo takes this password. Nothing is remembered from the last time.
sudo_takes() { runuser -u armada -- sudo -k -S -p '' true <<<"$1" 2>>"$work/log"; }

refuses() { ! "$@" 2>/dev/null; }

export PATH=/usr/sbin:/usr/bin
# There is no systemd here to tell Android about it.
expect "Armada's password works before the setup" sudo_takes armada
expect "a name is saved" answers '{}' '{"name": "J\u00f6rg T"}'
expect "where every program looks for it" test "$(getent passwd armada | cut -d: -f5)" = "Jörg T"
expect "a PIN has four digits at least" answers '{"error": "pin"}' '{"pin": "123"}'
expect "and only digits" answers '{"error": "pin"}' '{"pin": "12a4"}'
expect "the first PIN needs no password" answers '{}' '{"pin": "1234"}'
expect "sudo takes the PIN" sudo_takes 1234
expect "and no longer Armada's password" refuses sudo_takes armada
expect "only root can read the PIN" test "$(stat -c '%U %a' /var/lib/thor/pin)" = "root 600"
expect "another PIN needs the old one" answers '{"error": "old"}' '{"pin": "9999", "old": "4321"}'
expect "which stays then" sudo_takes 1234
expect "a wrong old one is noticed by itself" answers '{"error": "old"}' '{"old": "4321"}'
expect "a right one too" answers '{}' '{"old": "1234"}'
expect "with it, there is a new PIN" answers '{}' '{"pin": "24680246", "old": "1234"}'
expect "sudo takes the new PIN" sudo_takes 24680246
# Without a terminal to ask on, sudo prints its question.
expect "sudo asks for a PIN" bash -c "runuser -u armada -- sudo -k -S true <<<24680246 2>&1 | grep -q '^PIN: '"

# --- SSH ---
# What systemd does at a very first start. The rest of it doesn't matter here.
echo "      /etc/machine-id: $(ls -l /etc/machine-id 2>&1) $(head -c 40 /etc/machine-id 2>/dev/null)"
expect "SSH is off in the image" refuses systemctl is-enabled --quiet sshd.service sshd.socket
systemctl preset-all --preset-mode=enable-only >/dev/null 2>&1 || true
expect "the first start turned on what it should" systemctl is-enabled --quiet NetworkManager.service
expect "but not SSH" refuses systemctl is-enabled --quiet sshd.service sshd.socket
cat >"$work/pin" <<'END'
#!/bin/sh
echo "$SSH_PIN"
END
chmod 0755 "$work" "$work/pin"
mkdir -p /run/sshd /usr/share/empty.sshd
ssh-keygen -q -t ed25519 -N '' -f "$work/key"
# OpenSSH also makes an address wait after wrong tries. That would hide what is tested here.
/usr/sbin/sshd -h "$work/key" -p 2222 -o ListenAddress=127.0.0.1 -o PerSourcePenalties=no -E "$work/log"
login() {
    SSH_PIN=$1 SSH_ASKPASS=$work/pin SSH_ASKPASS_REQUIRE=force timeout 20 ssh -p 2222 -o StrictHostKeyChecking=no \
        -o UserKnownHostsFile=/dev/null -o NumberOfPasswordPrompts=1 -o PubkeyAuthentication=no -o LogLevel=ERROR armada@127.0.0.1 true
}
expect "SSH takes the PIN" login 24680246
for _ in {1..5}; do login 0000 2>/dev/null || true; done
expect "after five wrong ones, SSH doesn't take the right one either" refuses login 24680246
expect "sudo doesn't mind" sudo_takes 24680246
faillock --user armada --reset
expect "and it ends" login 24680246
[[ $failed -eq 0 ]] || cat "$work/log"
exit "$failed"
