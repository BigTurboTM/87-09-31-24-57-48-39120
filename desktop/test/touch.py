#!/usr/bin/python3 -I
"""Two virtual touchscreens, named and laid out like the Thor's, a mouse, the AYN button and the controller.

Reads commands from a pipe: <top|bottom> <x0> <y0> <x1> <y1> <seconds> <fingers>
                         or: mouse <dx> <dy>
                         or: ayn (the key it becomes) or aynkey (the button itself, for InputPlumber)
                         or: pad <type> <code> <value> <seconds> (of the controller itself, for InputPlumber)
                         or: combo <first key> <second key> (of the controller, the first one held)
                         or: rest <seconds> (a finger on the trackpad, while other commands go on)
                         or: type <ms between reports> <x>,<y>,<down>,<up> ...
Positions are fractions of the screen as it is held, and are turned into the
panel's own, sideways, coordinates here. More fingers go beside the first.
Typing is on the bottom screen, with the times of each tap in ms. Taps can overlap.
Usage: touch.py <pipe>
"""

import fcntl
import os
import struct
import sys
import threading
import time

UI_DEV_CREATE = 0x5501
UI_DEV_SETUP = 0x405C5503
UI_ABS_SETUP = 0x401C5504
UI_SET_EVBIT = 0x40045564
UI_SET_KEYBIT = 0x40045565
UI_SET_RELBIT = 0x40045566
UI_SET_PROPBIT = 0x4004556E
UI_SET_PHYS = 0x4008556C
EV_SYN, EV_KEY, EV_REL, EV_ABS = 0, 1, 2, 3
BTN_LEFT, BTN_TOUCH = 0x110, 0x14A
KEY_F14, KEY_F24 = 184, 194
REL_X, REL_Y = 0, 1
ABS_X, ABS_Y, SLOT, MT_X, MT_Y, TRACKING = 0, 1, 0x2F, 0x35, 0x36, 0x39
SIZES = {"top": (1080, 1920), "bottom": (1080, 1240)}


def create(name, size):
    fd = os.open("/dev/uinput", os.O_WRONLY)
    fcntl.ioctl(fd, UI_SET_EVBIT, EV_KEY)
    fcntl.ioctl(fd, UI_SET_EVBIT, EV_ABS)
    fcntl.ioctl(fd, UI_SET_KEYBIT, BTN_TOUCH)
    fcntl.ioctl(fd, UI_SET_PROPBIT, 1)  # INPUT_PROP_DIRECT
    for code, high in ((ABS_X, size[0]), (ABS_Y, size[1]), (SLOT, 9),
                       (MT_X, size[0]), (MT_Y, size[1]), (TRACKING, 65535)):
        # A resolution of 16 units per mm, as libinput wants one.
        info = struct.pack("6i", 0, 0, high, 0, 0, 16 if code in (ABS_X, ABS_Y, MT_X, MT_Y) else 0)
        fcntl.ioctl(fd, UI_ABS_SETUP, struct.pack("H2x", code) + info)
    fcntl.ioctl(fd, UI_DEV_SETUP, struct.pack("4H80sI", 0x18, 1, len(name), 1, name.encode(), 0))
    fcntl.ioctl(fd, UI_DEV_CREATE)
    return fd


def create_mouse():
    fd = os.open("/dev/uinput", os.O_WRONLY)
    fcntl.ioctl(fd, UI_SET_EVBIT, EV_KEY)
    fcntl.ioctl(fd, UI_SET_EVBIT, EV_REL)
    fcntl.ioctl(fd, UI_SET_KEYBIT, BTN_LEFT)
    fcntl.ioctl(fd, UI_SET_RELBIT, REL_X)
    fcntl.ioctl(fd, UI_SET_RELBIT, REL_Y)
    name = b"test_mouse"
    fcntl.ioctl(fd, UI_DEV_SETUP, struct.pack("4H80sI", 3, 1, 2, 1, name, 0))
    fcntl.ioctl(fd, UI_DEV_CREATE)
    return fd


def create_key(name, key, phys=None, bus=0x19):
    fd = os.open("/dev/uinput", os.O_WRONLY)
    fcntl.ioctl(fd, UI_SET_EVBIT, EV_KEY)
    fcntl.ioctl(fd, UI_SET_KEYBIT, key)
    if phys:
        fcntl.ioctl(fd, UI_SET_PHYS, phys + b"\0")
    fcntl.ioctl(fd, UI_DEV_SETUP, struct.pack("4H80sI", bus, 1, 1, 0x100, name, 0))
    fcntl.ioctl(fd, UI_DEV_CREATE)
    return fd


def create_pad():
    """The Thor's controller, as its driver describes it."""
    fd = os.open("/dev/uinput", os.O_WRONLY)
    fcntl.ioctl(fd, UI_SET_EVBIT, EV_KEY)
    fcntl.ioctl(fd, UI_SET_EVBIT, EV_ABS)
    for key in (*range(0x130, 0x132), 0x133, 0x134, 0x136, 0x137, *range(0x13A, 0x13F), *range(0x220, 0x224), 0x116):
        fcntl.ioctl(fd, UI_SET_KEYBIT, key)
    for axis in range(6):
        low = 0 if axis in (2, 5) else -1408
        fcntl.ioctl(fd, UI_ABS_SETUP, struct.pack("H2x6i", axis, 0, low, 1408, 0, 0, 0))
    fcntl.ioctl(fd, UI_SET_PHYS, b"rsinput-gamepad/input0\0")
    fcntl.ioctl(fd, UI_DEV_SETUP, struct.pack("4H80sI", 5, 0x2020, 0x3001, 1, b"AYN Odin2 Gamepad", 0))
    fcntl.ioctl(fd, UI_DEV_CREATE)
    return fd


def emit(fd, *events):
    for kind, code, value in (*events, (EV_SYN, 0, 0)):
        os.write(fd, struct.pack("llHHi", 0, 0, kind, code, value))


def type_taps(fd, size, interval, taps):
    """Type like on the Thor's lower panel.

    It gives a finger the lowest free number, and the driver looks at it every few
    ms. If a finger lifts in between and the next one gets its number, that looks
    like one finger that moved.
    """
    taps = sorted(taps, key=lambda tap: tap[2])
    numbers = []
    for i, (_, _, down, _) in enumerate(taps):
        used = {numbers[j] for j in range(i) if taps[j][3] > down}
        numbers.append(min(set(range(10)) - used))
    start = time.monotonic()
    before, tracking, report = {}, 30000, 0
    while before or report * interval <= taps[-1][3]:
        now = report * interval
        time.sleep(max(0, start + now / 1000 - time.monotonic()))
        fingers = {number: tap for number, tap in zip(numbers, taps) if tap[2] <= now < tap[3]}
        events = []
        for slot in sorted(before.keys() | fingers.keys()):
            events.append((EV_ABS, SLOT, slot))
            if slot not in fingers:
                events.append((EV_ABS, TRACKING, -1))
                continue
            if slot not in before:
                tracking += 1
                events.append((EV_ABS, TRACKING, tracking))
            x, y, *_ = fingers[slot]
            events += [(EV_ABS, MT_X, int((1 - y) * (size[0] - 1)) + report % 2), (EV_ABS, MT_Y, int(x * (size[1] - 1)))]
        if events:
            emit(fd, *events, (EV_KEY, BTN_TOUCH, 1 if fingers else 0))
        before = fingers
        report += 1


def rest(fd, size, seconds):
    """Rest a finger in the upper middle of the lower screen."""
    emit(fd, (EV_ABS, SLOT, 0), (EV_ABS, TRACKING, 60000), (EV_ABS, MT_X, int(0.9 * size[0])),
         (EV_ABS, MT_Y, size[1] // 2), (EV_KEY, BTN_TOUCH, 1))
    time.sleep(seconds)
    emit(fd, (EV_ABS, SLOT, 0), (EV_ABS, TRACKING, -1), (EV_KEY, BTN_TOUCH, 0))


def main(pipe):
    devices = {name: create(f"{name}_touchscreen", size) for name, size in SIZES.items()}
    mouse = create_mouse()
    controller = create_pad()
    keys = {"ayn": (create_key(b"test_ayn", KEY_F14), KEY_F14),
            # InputPlumber skips virtual devices, except on the Bluetooth bus.
            "aynkey": (create_key(b"gpio-keys-ayn", KEY_F24, b"gpio-keys/input0", bus=5), KEY_F24)}
    os.mkfifo(pipe)
    os.chmod(pipe, 0o666)
    tracking = 0
    while True:
        with open(pipe, encoding="ascii") as commands:
            for line in commands:
                name, *numbers = line.split()
                if name in keys:
                    fd, key = keys[name]
                    emit(fd, (EV_KEY, key, 1))
                    time.sleep(0.1)
                    emit(fd, (EV_KEY, key, 0))
                    print(name, flush=True)
                    continue
                if name == "pad":
                    kind, code, value = map(int, numbers[:3])
                    emit(controller, (kind, code, value))
                    time.sleep(float(numbers[3]))
                    emit(controller, (kind, code, 0))
                    print(line.strip(), flush=True)
                    continue
                if name == "combo":
                    keys_down = [int(number, 0) for number in numbers]
                    for value, order in ((1, keys_down), (0, reversed(keys_down))):
                        for key in order:
                            emit(controller, (EV_KEY, key, value))
                            time.sleep(0.15)
                    print(line.strip(), flush=True)
                    continue
                if name == "rest":
                    threading.Thread(target=rest, args=(devices["bottom"], SIZES["bottom"], float(numbers[0]))).start()
                    print(line.strip(), flush=True)
                    continue
                if name == "mouse":
                    dx, dy = map(int, numbers)
                    for _ in range(50):
                        emit(mouse, (EV_REL, REL_X, dx // 50), (EV_REL, REL_Y, dy // 50))
                        time.sleep(0.01)
                    print(line.strip(), flush=True)
                    continue
                if name == "type":
                    taps = [tuple(map(float, tap.split(","))) for tap in numbers[1:]]
                    type_taps(devices["bottom"], SIZES["bottom"], float(numbers[0]), taps)
                    print(f"typed {len(taps)}", flush=True)
                    continue
                x0, y0, x1, y1, seconds, fingers = map(float, numbers)
                fd, (width, height) = devices[name], SIZES[name]
                steps = max(1, int(seconds * 100))
                for step in range(steps + 1):
                    x = x0 + (x1 - x0) * step / steps
                    y = y0 + (y1 - y0) * step / steps
                    events = []
                    for finger in range(int(fingers)):
                        # Held sideways: the panel's right edge is up.
                        px, py = int((1 - y) * (width - 1)), int((x + 0.12 * finger) * (height - 1))
                        events += [(EV_ABS, SLOT, finger)]
                        if step == 0:
                            tracking += 1
                            events += [(EV_ABS, TRACKING, tracking)]
                        events += [(EV_ABS, MT_X, px), (EV_ABS, MT_Y, py)]
                    if step == 0:
                        events += [(EV_KEY, BTN_TOUCH, 1)]
                    emit(fd, *events)
                    time.sleep(0.01)
                lift = [event for finger in range(int(fingers))
                        for event in ((EV_ABS, SLOT, finger), (EV_ABS, TRACKING, -1))]
                emit(fd, *lift, (EV_KEY, BTN_TOUCH, 0))
                print(line.strip(), flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
