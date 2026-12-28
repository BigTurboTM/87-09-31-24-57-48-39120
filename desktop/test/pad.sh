#!/bin/bash
# The AYN button and the controller, with the image's own InputPlumber.
# Runs in the booted test container, as the user, before the desktop does.
set -uo pipefail

seen=/results/game-keyboard
failed=0

wait_for() {
    local what=$1 seconds=$2
    shift 2
    for ((i = 0; i < seconds * 4; i++)); do
        if "$@"; then echo "ok    $what"; return; fi
        sleep 0.25
    done
    echo "FAIL  $what"
    failed=1
}
# With the product: the test machine has a mouse from Microsoft.
xbox() { grep -q 'Vendor=045e Product=0b12' /proc/bus/input/devices; }
# The kernel's driver adds the gyroscope as a device of its own.
playstation() { ! xbox && grep -A8 'Vendor=054c Product=0ce6' /proc/bus/input/devices | grep -q '^N: .*Motion Sensors'; }
deck() { ! xbox && ! playstation && grep -qi '^HID_ID=.*28DE:.*12F0$' /sys/class/hidraw/*/device/uevent 2>/dev/null; }
sources() { busctl get-property org.shadowblip.InputPlumber /org/shadowblip/InputPlumber/CompositeDevice0 \
    org.shadowblip.Input.CompositeDevice SourceDevicePaths 2>&1; }
managed() { [[ $(sources) == "as 2 "* ]]; }

wait_for "InputPlumber takes the AYN button and the controller" 20 managed
sources
/usr/libexec/armada/controller-type get
systemctl --user start thor-desktop-pad.service
wait_for "without Steam, the desktop has a PlayStation controller with a gyroscope" 5 playstation
no_trackpad() {
    local all
    all=$(udevadm info --export-db --subsystem-match=input | grep -A30 '^P: .*054C:0CE6')
    grep -q '^E: LIBINPUT_IGNORE_DEVICE=1' <<<"$all" && ! grep -q '^E: ID_INPUT_TOUCHPAD=1' <<<"$all"
}
wait_for "which doesn't count as a trackpad" 5 no_trackpad
thor-controller xbox
wait_for "it can be an Xbox controller instead" 5 xbox
thor-controller playstation
wait_for "and a PlayStation one again" 5 playstation

# The program that writes down the keys has to have opened it.
wait_for "InputPlumber has a keyboard" 10 grep -q '^device inputplumber ' "$seen"
sent=$(wc -l <"$seen")
echo aynkey >/pipes/touch
pressed() { tail -n "+$((sent + 1))" "$seen" | grep -qx 'inputplumber 184 1'; }
wait_for "the AYN button is a key" 5 pressed

# Steam, as far as its process can be recognized.
mkdir -p ~/steam/steamrtarm64
cp /usr/bin/sleep ~/steam/steamrtarm64/steam
~/steam/steamrtarm64/steam 1000 &
steam=$!
systemctl --user start thor-desktop-steam.service
wait_for "Steam gets the Steam Deck controller" 10 deck
sleep 18
wait_for "and keeps it" 1 deck
kill "$steam"
wait_for "after Steam, the PlayStation controller is back" 30 playstation
systemctl --user stop thor-desktop-pad.service
wait_for "after the desktop, the chosen one is back" 5 deck

# InputPlumber gets stuck once in a while. Each switch has to work all the same.
rounds() {
    for round in {1..60}; do
        # systemd refuses many starts in a row otherwise.
        systemctl --user reset-failed thor-desktop-pad.service 2>/dev/null
        systemctl --user start thor-desktop-pad.service && playstation || { echo "round $round: no PlayStation controller"; return 1; }
        systemctl --user stop thor-desktop-pad.service
        ! playstation || { echo "round $round: still the PlayStation one"; return 1; }
    done
}
if rounds; then echo "ok    the controller switches 60 times"; else echo "FAIL  the controller switches 60 times"; failed=1; fi
# What desktop-pad does then, as the same user.
restart() { systemctl --no-ask-password restart inputplumber.service armada-controller-type.service; }
before=$(systemctl show -P MainPID inputplumber.service)
restart
restarted() { local pid; pid=$(systemctl show -P MainPID inputplumber.service); ((pid > 0 && pid != before)); }
wait_for "a restart of InputPlumber is allowed" 5 restarted
wait_for "after it, the chosen one is back" 10 deck
systemctl --user start thor-desktop-pad.service
wait_for "and it switches again" 5 playstation
systemctl --user stop thor-desktop-pad.service
echo "      InputPlumber was stuck $(journalctl --user -b -u thor-desktop-pad -u thor-desktop-steam | grep -c 'is stuck') times"

if ((failed)); then
    systemctl --user status --no-pager -l thor-desktop-pad.service thor-desktop-steam.service
    grep -E '^(I|N):' /proc/bus/input/devices
    grep -H HID_ID /sys/class/hidraw/*/device/uevent
fi
exit "$failed"
