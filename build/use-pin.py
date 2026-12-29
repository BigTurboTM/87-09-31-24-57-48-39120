#!/usr/bin/python3 -I
"""Make the system fit a password that is a PIN. Runs inside the image."""

import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/")

# Over the network, somebody could try all PINs. After five wrong ones, nobody gets in
# with a password for 15 minutes. SSH is off until it is turned on, and keys still work.
SSHD = ROOT / "etc/pam.d/sshd"
OLD_AUTH = "auth       substack     password-auth\n"
LIMIT = "deny=5 unlock_time=900"
NEW_AUTH = f"""auth       required     pam_faillock.so preauth silent {LIMIT}
auth       [success=1 default=ignore]    pam_unix.so
auth       [default=die]    pam_faillock.so authfail {LIMIT}
auth       required     pam_faillock.so authsucc {LIMIT}
"""


def main():
    text = SSHD.read_text(encoding="utf-8")
    if text.count(OLD_AUTH) != 1:
        sys.exit(f"{SSHD} changed")
    if not any(ROOT.glob("usr/lib*/security/pam_faillock.so")):
        sys.exit("pam_faillock is gone")
    SSHD.write_text(text.replace(OLD_AUTH, NEW_AUTH), encoding="utf-8")

    # sudo asks for it by its name.
    sudoers = ROOT / "etc/sudoers.d/thor-pin"
    sudoers.write_text('Defaults passprompt="PIN: "\n', encoding="utf-8")
    sudoers.chmod(0o440)


if __name__ == "__main__":
    main()
