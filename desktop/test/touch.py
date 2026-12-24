#!/usr/bin/python3 -I
"""Two virtual touchscreens, named and laid out like the Thor's, and a mouse.

Reads commands from a pipe: <top|bottom> <x0> <y0> <x1> <y1> <seconds> <fingers>
                         or: mouse <dx> <dy>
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
import time

UI_DEV_CREATE = 0x5501
UI_DEV_SETUP = 0x405C5503
UI_ABS_SETUP = 0x401C5504
UI_SET_EVBIT = 0x40045564
UI_SET_KEYBIT = 0x40045565
UI_SET_RELBIT = 0x40045566
UI_SET_PROPBIT = 0x4004556E
EV_SYN, EV_KEY, EV_REL, EV_ABS = 0, 1, 2, 3
BTN_LEFT, BTN_TOUCH = 0x110, 0x14A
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


def emit(fd, *events):
    for kind, code, value in (*events, (EV_SYN, 0, 0)):
        os.write(fd, struct.pack("llHHi", 0, 0, kind, code, value))


def type_taps(fd, size, interval, taps):
    """Report all fingers at once every few ms, like a real panel does."""
    slots, tracking = {}, 30000
    start = time.monotonic()
    waiting = sorted(taps, key=lambda tap: tap[2])
    report = 0
    while waiting or slots:
        now = report * interval
        time.sleep(max(0, start + now / 1000 - time.monotonic()))
        events, free = [], set(range(10)) - set(slots)
        for slot, (x, y, _, up) in list(slots.items()):
            if up <= now:
                del slots[slot]
                events += [(EV_ABS, SLOT, slot), (EV_ABS, TRACKING, -1)]
            else:
                events += [(EV_ABS, SLOT, slot), (EV_ABS, MT_X, int((1 - y) * (size[0] - 1)) + report % 2)]
        while waiting and waiting[0][2] <= now:
            x, y, *_ = tap = waiting.pop(0)
            slots[slot := min(free)] = tap
            free.remove(slot)
            tracking += 1
            events += [(EV_ABS, SLOT, slot), (EV_ABS, TRACKING, tracking),
                       (EV_ABS, MT_X, int((1 - y) * (size[0] - 1))), (EV_ABS, MT_Y, int(x * (size[1] - 1)))]
        if events:
            emit(fd, *sorted_slots(events), (EV_KEY, BTN_TOUCH, 1 if slots else 0))
        report += 1


def sorted_slots(events):
    """The same events, with the slots in order."""
    groups = []
    for event in events:
        if event[1] == SLOT:
            groups.append([])
        groups[-1].append(event)
    return [event for group in sorted(groups, key=lambda group: group[0][2]) for event in group]


def main(pipe):
    devices = {name: create(f"{name}_touchscreen", size) for name, size in SIZES.items()}
    mouse = create_mouse()
    os.mkfifo(pipe)
    os.chmod(pipe, 0o666)
    tracking = 0
    while True:
        with open(pipe, encoding="ascii") as commands:
            for line in commands:
                name, *numbers = line.split()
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
