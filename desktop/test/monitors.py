#!/usr/bin/python3 -I
"""Print the screens as X11 programs and games see them, the main one first."""

import ctypes
import sys
import time


class Monitor(ctypes.Structure):
    _fields_ = [("name", ctypes.c_ulong), ("primary", ctypes.c_int), ("automatic", ctypes.c_int),
                ("outputs_count", ctypes.c_int), ("x", ctypes.c_int), ("y", ctypes.c_int),
                ("width", ctypes.c_int), ("height", ctypes.c_int), ("mm_width", ctypes.c_int),
                ("mm_height", ctypes.c_int), ("outputs", ctypes.c_void_p)]


x11 = ctypes.CDLL("libX11.so.6")
xrandr = ctypes.CDLL("libXrandr.so.2")
x11.XOpenDisplay.restype = ctypes.c_void_p
x11.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
x11.XDefaultRootWindow.restype = ctypes.c_ulong
x11.XGetAtomName.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
x11.XGetAtomName.restype = ctypes.c_char_p
xrandr.XRRGetMonitors.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.POINTER(ctypes.c_int)]
xrandr.XRRGetMonitors.restype = ctypes.POINTER(Monitor)

display = x11.XOpenDisplay(None)
if not display:
    sys.exit("no X11 display")
# Xwayland learns about the screens right after it starts.
time.sleep(1)
count = ctypes.c_int()
monitors = xrandr.XRRGetMonitors(display, x11.XDefaultRootWindow(display), 1, ctypes.byref(count))
for monitor in sorted(monitors[:count.value], key=lambda m: not m.primary):
    print(x11.XGetAtomName(display, monitor.name).decode(), "primary" if monitor.primary else "-",
          f"{monitor.width}x{monitor.height}+{monitor.x}+{monitor.y}")
