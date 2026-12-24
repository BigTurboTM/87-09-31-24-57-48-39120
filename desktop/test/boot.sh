#!/bin/bash
# The test container's first process.
set -euo pipefail

# For the test only, never part of the image. Once systemd runs, it takes over
# name lookups and nothing can be downloaded.
mkdir /tmp/tools
dnf5 -yq download --arch=aarch64 --destdir /tmp/tools grim seatd
for rpm in /tmp/tools/*.rpm; do
    rpm2archive -n - <"$rpm" | tar -x -C / ./usr/bin
done

# The machine running the test already looks after its devices.
systemctl mask -q systemd-udevd.service systemd-udevd-{control,kernel}.socket \
    systemd-udev-{trigger,settle}.service
mkdir -p /etc/systemd/journald.conf.d; printf "[Journal]\nRateLimitIntervalSec=0\n" >/etc/systemd/journald.conf.d/x.conf
touch /results/booting
exec /sbin/init --unit=basic.target
