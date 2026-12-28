#!/usr/bin/python3
"""Throwaway: our Radio with the real BlueZ, on a simulated adapter near a simulated phone."""
import asyncio, importlib.machinery, importlib.util, subprocess, sys, threading, time
from bumble.controller import Controller
from bumble.link import LocalLink
from bumble.transport import open_transport
from bumble import hci
sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("ab", "rootfs/usr/libexec/thor/android-bluetooth")
ab = importlib.util.module_from_spec(importlib.util.spec_from_loader("ab", loader)); loader.exec_module(ab)
EID = bytes(range(20)); adv = asyncio.Event()

async def simulate():
    link = LocalLink()
    async with await open_transport("vhci") as t:
        adapter = Controller("adapter", host_source=t.source, host_sink=t.sink, link=link, public_address="F0:F1:F2:F3:F4:F5")
        # Bumble only sends messages that invite connections. A phone's doesn't, so make the report here.
        data = bytes((23, 0x16, 0xF9, 0xFF)) + EID; address = hci.Address("5A:11:22:33:44:55"); scans = 0
        for n in range(300):
            await asyncio.sleep(0.2)
            if not adapter.le_scan_enable: continue
            scans += 1
            if scans == 1: print("the adapter listens", adapter.le_features, flush=True)
            if adapter.le_features & hci.LeFeatureMask.LE_EXTENDED_ADVERTISING:
                adapter.send_hci_packet(hci.HCI_LE_Extended_Advertising_Report_Event([hci.HCI_LE_Extended_Advertising_Report_Event.Report(event_type=0x10, address_type=1, address=address, primary_phy=hci.Phy.LE_1M, secondary_phy=0, advertising_sid=255, tx_power=127, rssi=-50, periodic_advertising_interval=0, direct_address_type=0, direct_address=hci.Address.ANY, data=data)]))
            else:
                adapter.send_hci_packet(hci.HCI_LE_Advertising_Report_Event([hci.HCI_LE_Advertising_Report_Event.Report(event_type=3, address_type=1, address=address, data=data, rssi=-50)]))
threading.Thread(target=lambda: asyncio.run(simulate()), daemon=True).start(); time.sleep(6)
print(subprocess.run("timeout 5 bluetoothctl show | head -8", shell=True, capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout)
import dbus, dbus.mainloop.glib
from gi.repository import GLib
dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
loop = GLib.MainLoop(); got = []
found = lambda *m: (got.append(m), print("FOUND", m, ab.Chip.report(*m).hex(), flush=True))
radio = ab.Radio(dbus.SystemBus(), GLib, dbus, found, lambda on: print("power", on, flush=True))
GLib.timeout_add_seconds(1, lambda: (print("turn on"), radio.turn_on(), False)[2])
GLib.timeout_add_seconds(3, lambda: (radio.listen(True), False)[1])
GLib.timeout_add_seconds(18, lambda: (print("messages:", len(got)), radio.listen(False), False)[2])
GLib.timeout_add_seconds(26, lambda: (loop.quit(), False)[1])
loop.run()
print("listening after stop:", radio.listening)
sys.exit(0 if len(got) > 2 and got[0][4] == EID else 1)
