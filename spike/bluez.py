#!/usr/bin/python3
"""Throwaway: a BlueZ whose phone sends what is written to /run/phone (hex)."""
import os, dbus, dbus.service, dbus.mainloop.glib
from gi.repository import GLib
dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
bus = dbus.SystemBus(); name = dbus.service.BusName("org.bluez", bus)
on = {"Powered": dbus.Boolean(True)}; scan = [False]
class Root(dbus.service.Object):
    @dbus.service.method("org.freedesktop.DBus.ObjectManager", out_signature="a{oa{sa{sv}}}")
    def GetManagedObjects(self): return {"/org/bluez/hci0": {"org.bluez.Adapter1": on}}
    @dbus.service.signal("org.freedesktop.DBus.ObjectManager", signature="oa{sa{sv}}")
    def InterfacesAdded(self, p, i): pass
class Adapter(dbus.service.Object):
    @dbus.service.method("org.bluez.Adapter1", in_signature="a{sv}")
    def SetDiscoveryFilter(self, f): print("filter", dict(f), flush=True)
    @dbus.service.method("org.bluez.Adapter1")
    def StartDiscovery(self): scan[0] = True; print("START", flush=True)
    @dbus.service.method("org.bluez.Adapter1")
    def StopDiscovery(self): scan[0] = False; print("STOP", flush=True)
    @dbus.service.method("org.freedesktop.DBus.Properties", in_signature="ssv")
    def Set(self, i, k, v): print("set", k, v, flush=True); on[k] = v; self.PropertiesChanged(i, {k: v}, [])
    @dbus.service.signal("org.freedesktop.DBus.Properties", signature="sa{sv}as")
    def PropertiesChanged(self, i, v, g): pass
root = Root(bus, "/"); adapter = Adapter(bus, "/org/bluez/hci0")
def tick():
    if scan[0] and os.path.exists("/run/phone"):
        data = bytes.fromhex(open("/run/phone").read().strip())
        if data: root.InterfacesAdded("/org/bluez/hci0/dev_5A_11_22_33_44_55", {"org.bluez.Device1": {"RSSI": dbus.Int16(-50), "ServiceData": dbus.Dictionary({"0000fff9-0000-1000-8000-00805f9b34fb": dbus.Array(data, signature="y", variant_level=1)}, signature="sv", variant_level=1)}})
    return True
GLib.timeout_add(300, tick); GLib.MainLoop().run()
