# Our OS for the AYN Thor

[Armada](https://github.com/armada-os/armada) with a small layer of our own on top. Working name only.

## What it changes

- **Sticks:** a response curve in the controller driver. Small movements are finer, a full push is still full speed. The controller also reports smaller movements, more often.
- **CPU:** the Eco and Balanced profiles use the `schedutil` governor, which lets the kernel place work on the most efficient cores.
- **Background programs:** desktop and office leftovers no longer start (see below), and battery readings for Steam no longer start five new processes every two seconds.
- **Sleep:** Bluetooth is switched off while the Thor sleeps, and back on when it wakes. Ten power converters are no longer held in high-power mode, asleep or awake, which is how Android runs them.

## Install

You need Armada 20261109 or newer on the Thor. In a terminal:

```
armada-rebase bigturbotm:stable
```

Then restart. Games, saves and settings stay. Updates then come from this repository through Armada's normal update screen.

To go back: hold volume down while starting and pick the entry marked Rollback, or run `armada-rebase armada-os:stable` and restart.

## Sticks

```
thor-sticks                 show the current curve
thor-sticks precise         finer near the centre (default)
thor-sticks linear          Armada's normal response
thor-sticks 80              your own strength, 0 to 100
thor-sticks 40 right        one stick only
```

Changes apply immediately and are kept. Calibrating the sticks in Armada Control still works and is worth doing once.

## Background programs

```
thor-background                      list them, with what each one does
sudo thor-background on phone-link   let one run again (then restart)
sudo thor-background off phone-link
```

Off by default: Fedora's crash reporter, network name announcements, company logins, hard disk monitoring, KDE push messages, KDE Connect and the file search index. `tuned` is off for good, because it changes the CPU governor behind Armada's power profiles; Armada has since removed it too. Desktop Mode's power slider now sets Armada's own Eco, Balanced and Performance profiles.

## How it is built

`.github/workflows/build.yml` runs on every change here and checks for a new stable Armada release once a day. It takes Armada's published image, rebuilds only the stick driver from the exact source of that release, and adds one layer with our files. If Armada changes something we depend on, the build stops and the last good version stays published.

- `driver/`: the curve, the driver patch, and the check that the driver fits Armada's kernel
- `rootfs/`: files added to the system
- `backports/`: things a later Armada release already has, used until it arrives
- `build/`: how the changes (and the early boot image, which has its own copy of the stick driver) are applied and packed
- `tests/`: `cc -o /tmp/t tests/test_curve.c && /tmp/t` and `python3 -m unittest discover tests`

The driver patch is GPL-2.0-only, like the driver it changes. Images are not signed yet.
