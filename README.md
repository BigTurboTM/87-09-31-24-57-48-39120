# Our OS for the AYN Thor

[Armada](https://github.com/armada-os/armada) with a small layer of our own on top. Working name only.

## What it changes

- **Sticks:** a response curve in the controller driver. Small movements are finer, a full push is still full speed. The controller also reports smaller movements, more often.
- **CPU:** the Eco and Balanced profiles use the `schedutil` governor, which lets the kernel place work on the most efficient cores.
- **Desktop:** Desktop Mode opens a desktop made for touch and both screens. Armada's two Plasma desktops stay as choices.
- **Game Mode:** the bottom screen shows the same keyboard and trackpad (see below).
- **Main screen:** the top screen is the main one in every desktop (see below).
- **Background programs:** desktop and office leftovers no longer start (see below), and battery readings for Steam no longer start five new processes every two seconds.
- **Apps:** most of Armada's default apps are gone (see below).
- **Sleep:** Bluetooth is switched off while the Thor sleeps, and back on when it wakes. Ten power converters are no longer held in high-power mode, asleep or awake, which is how Android runs them. The press that wakes it no longer sends it back to sleep, and opening the lid while it is still going to sleep keeps it awake. Closing the lid again soon after waking takes up to 5 seconds to work, not 30.

## Install

You need Armada 20261109 or newer on the Thor. In a terminal:

```
armada-rebase bigturbotm:stable
```

Then restart. Games, saves and settings stay. Updates then come from this repository.

To go back: hold volume down while starting and pick the entry marked Rollback, or run `armada-rebase armada-os:stable` and restart.

## Update

In a terminal:

```
thor-update                 look for an update and install it
thor-update status          only look
```

Then restart. Steam's update screen installs the same updates. All of them only ever install this image: if the running image can't be identified, the update stops instead of installing Armada's.

## Sticks

```
thor-sticks                 show the current curve
thor-sticks precise         finer near the centre (default)
thor-sticks linear          Armada's normal response
thor-sticks 80              your own strength, 0 to 100
thor-sticks 40 right        one stick only
```

Changes apply immediately and are kept. Calibrating the sticks in Armada Control still works and is worth doing once.

## Desktop

The desktop is [Pond](https://github.com/bflycomputer/pond-interface), adapted for the Thor. Desktop Mode opens it by default. To use Plasma instead, pick Plasma Desktop in Armada Control or run `thor-desktop plasma` in a terminal; `thor-desktop pond` goes back.

On a Thor that had Plasma before, the first start after the update changes the choice to Pond, once. What you pick after that is kept.

Apps open on the top screen and sit side by side in a row. Each fills the screen, and Resize lets two share it. The bottom screen is a keyboard and trackpad that stay there. A window that ends up on that screen moves to the top one.

Apps that use both screens are the exception. When one fills both, its lower window covers the keyboard until it closes. Swipe up from the bottom edge to bring the keyboard over it, and again to put it away. Azahar, melonDS and Cemu open their second window like any other, so it is moved to the bottom screen for them. For other apps with two windows, the action center has a switch for this, and it also takes the screen away from an app. The choices are kept in `~/.config/pond-interface/bottom-screen.json`.

- **Apps** lists your apps in place of the letters, and goes back to them. So does tapping Open apps in the sidebar. Tap the search field to type an app's name; the ones that fit appear on the trackpad, and Enter opens the first.
- **Close** closes the app on the top screen.
- **The AYN button** opens the action center, and closes it again: volume, brightness, a switch for each screen, and Game Mode. If the bottom screen is off, it turns it on first.
- **Notifications** come down from the top edge in a black bar. Tap one to open it, or push it back up. They stay in the sidebar after that.
- **Numbers and symbols** are small above the letters. Swipe down on a letter to type the one above it. The 123 key has the rest.
- **Suggestions** are in the bar above the letters: how the word goes on, which one may come next, and fixes for words with a mistake. Tap one to use it, or swipe a fix away to keep your word. A missing apostrophe, as in "dont", is put in by itself if the app tells what is in its text field, and can be undone in the bar. They are for English, and never appear for passwords.
- **It learns** the words you use and which follow each other, but only from apps that tell what is in their text field, and never from passwords. This stays on the Thor, in `~/.local/share/pond-interface/learned-words.json`. Delete that file to make it forget.
- **Trackpad:** one finger moves the mouse on the top screen, and a tap clicks. Two fingers scroll, and tap for a right click. Tap and then hold to drag.
- **Shift, Ctrl and Alt** stay down for the next key when tapped, or work like real ones when held. The keys are a US layout.
- **Swipe along the bottom edge** of the top screen to move between its windows.
- **Swipe up from the bottom edge** to see all windows.
- **Game Mode** is in the action center, and in Settings with the power buttons. Leaving the desktop closes your apps.

Each screen can be turned off by itself, in the action center or in a terminal:

```
thor-screen                 which ones are on
thor-screen bottom off      turn one off (top or bottom)
thor-screen top on          turn it back on
```

A screen that is off ignores touches, and its windows stay open. The last one can't be turned off. It stays off when the Thor sleeps or the lid closes, and both are on again after a restart. While the bottom one is off, Open apps is a list over your windows that also finds commands, such as the one that turns the screen back on, and a keyboard opens on the top screen when you tap a text field. If the desktop's panels ever hang, the AYN button turns on both screens.

**The controller** is an Xbox controller to every program while Steam isn't running. Armada's usual one is a virtual Steam Deck controller, which only Steam understands. When you start Steam, that one comes back, and goes again some seconds after Steam ends. Programs that are open at that moment see the controller being swapped. If you chose another type in Armada Control, that one is used all the time. Game Mode always has the one you chose.

The look is ours: grey glass, white line icons and the Inter font, with dark apps and grey folders to match. It is the theme "Glass" in Settings, Appearance, next to Pond's own. The last button in the sidebar hides it, and the white handle at the left edge brings it back. The theme is in `desktop/theme/`; the changes to Pond's own files are in `desktop/patches/pond-glass.patch`.

The screens turn off after 5 idle minutes, and on battery the Thor sleeps after 15. Settings, System, Sleep changes both.

The terminal is [kitty](https://sw.kovidgoyal.net/kitty/), as in Pond, with your settings in `~/.config/kitty/kitty.conf`. Plasma uses it too. To open something else with Super+Enter, change that line in `~/.config/niri/cfg/keybinds.kdl`, its title too.

A new terminal shows a picture beside details about the Thor, in an ornamental frame that is open at the bottom. All of it has one color, the second one of your wallpaper or of the daylight sky, and follows it; `thor-art color` shows the picture in its own colors and `thor-art mono` goes back. Your own `~/.config/fastfetch/config.jsonc` replaces them. To turn this off, put `shell .` in `~/.config/kitty/kitty.conf`.

Your own settings are in `~/.config/niri/cfg/` and are never overwritten. If a change there stops the desktop from starting, the next start sets the settings aside as `~/.config/niri.broken-<date>` and begins with fresh ones.

## Game Mode

The bottom screen is the same keyboard and trackpad, in place of Armada's Plasma. Games and Steam see an ordinary keyboard and mouse. It appears while Bottom Screen is on in Armada Control, under Settings; its brightness is there too.

- **Games that use both screens** get the bottom one while they run, and the keyboard returns afterwards. This works for the DS and 3DS emulators (melonDS and Azahar) from Armada's store, and for anything else that opens its own window there, such as Android games and streaming apps.
- **Suggestions** can't tell a password from other text here, so a word in one could get a suggestion. It learns nothing here.
- The keys don't reflect the top screen, as they do on the desktop.

The AYN button does nothing here yet, as before.

## Touch panel

Linux's driver reads the bottom touch panel so slowly that it loses quick taps, and sometimes misses that a finger lifts. `thor-touch` reads only what is needed and takes over while the Thor starts. If it can't, Linux's own driver keeps working. To go back to that one yourself: `sudo systemctl disable thor-touch`, then restart. `journalctl -b -u thor-touch` says which one is in use.

## Main screen

Game Mode always uses the top screen. Armada's Plasma desktops could end up on the bottom one, so there:

- The top screen is made the main one on every start of the desktop, not just the first. A monitor you connect and choose as the main screen stays that way.
- New windows open on the main screen, even right after typing on the bottom one. You can still move them. To turn this off: Settings, Window Management, KWin Scripts, "Open windows on the top screen".

In Pond, X11 programs and games now see the top screen first too.

## Background programs

```
thor-background                      list them, with what each one does
sudo thor-background on file-index   let one run again (then restart)
sudo thor-background off file-index
```

Off by default: network name announcements, company logins, hard disk monitoring, KDE push messages and the file search index. `tuned` is off for good, because it changes the CPU governor behind Armada's power profiles; Armada has since removed it too. Desktop Mode's power slider now sets Armada's own Eco, Balanced and Performance profiles.

## Apps

What's left: Dolphin, Firefox, kitty, Return to Game Mode and Steam, plus whatever you install.

**Deleted:** Bazaar, Heroic, Protontricks, Waydroid, KDE Connect, Konsole, Fedora's crash reporter, Armada's installer, and small utilities like Filelight and Help Center. The list is `build/removed-apps.txt`. The build stops if something we keep needs one of them.

Apps come from [Flathub](https://flathub.org), which is set up already:

```
flatpak search <word>        find an app and its ID
flatpak install flathub <ID>
flatpak uninstall <ID>
flatpak update               update the installed apps
```

**Hidden**, because something needs them:

- Ark, Gwenview and KWrite open archives, pictures and text files from Dolphin.
- System Settings, Menu Editor and Emoji Selector are part of Plasma.
- Armada Tools has the code that `thor-update` runs on. `armada-tools` in a terminal can also repair Steam.

That list is `build/hidden-apps.txt`.

## How it is built

`.github/workflows/build.yml` runs on every change here and checks for a new stable Armada release once a day. It takes Armada's published image, rebuilds only the stick driver from the exact source of that release, builds our driver for the bottom touch panel against it, and adds one layer with our files. If Armada changes something we depend on, the build stops and the last good version stays published.

- `driver/`: the stick curve with its driver patch, the touch driver, and the check that both fit Armada's kernel
- `desktop/`: how Pond's desktop is built, our changes to it and to [niri](https://github.com/niri-wm/niri), the window manager under it, and the bottom screen's controls (`deck/`) with their way to type and move the mouse (`input/`), which Game Mode's keyboard shares. `desktop/test/` runs the result on two virtual screens with virtual touchscreens and keeps pictures of it.
- `rootfs/`: files added to the system
- `backports/`: things a later Armada release already has, used until it arrives
- `build/`: how the changes (and the early boot image, which has its own copy of the stick driver) are applied and packed
- `tests/`: `cc -o /tmp/t tests/test_curve.c && /tmp/t`, the same with `test_touch.c`, and `python3 -m unittest discover tests`

The driver patch and the touch driver are GPL-2.0-only, like the drivers they come from. The niri patch is GPL-3.0-or-later, like niri. Pond is BSD-3-Clause, Quickshell is LGPL-3.0-only and its fonts are OFL-1.1. The keyboard and trackpad in `desktop/input/pad` are GPL-3.0-only; its words, and what it knows about which follow each other, have their own [license](desktop/input/pad/words-en.LICENSE.txt). Images are not signed yet.
