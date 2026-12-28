#!/usr/bin/python3
"""Throwaway: our Radio with the real BlueZ, on a simulated adapter near a simulated phone."""
import asyncio, importlib.machinery, importlib.util, subprocess, sys, threading, time
from bumble.controller import Controller
from bumble.link import LocalLink
from bumble.transport import open_transport
from bumble.host import Host
from bumble import hci
sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("ab", "rootfs/usr/libexec/thor/android-bluetooth")
ab = importlib.util.module_from_spec(importlib.util.spec_from_loader("ab", loader)); loader.exec_module(ab)
EID = bytes(range(20)); adv = asyncio.Event()

async def simulate():
    link = LocalLink()
    async with await open_transport("vhci") as t:
        Controller("adapter", host_source=t.source, host_sink=t.sink, link=link, public_address="F0:F1:F2:F3:F4:F5")
        phone = Controller("phone", link=link, public_address="E0:E1:E2:E3:E4:E5")
        host = Host(phone, phone) if False else Host(); host.controller = phone; await host.reset()
        import inspect
        data = bytes((23, 0x16, 0xF9, 0xFF)) + EID
        await host.send_command(hci.HCI_LE_Set_Random_Address_Command(random_address=hci.Address("5A:11:22:33:44:55")))
        await host.send_command(hci.HCI_LE_Set_Advertising_Parameters_Command(advertising_interval_min=160, advertising_interval_max=160, advertising_type=3, own_address_type=1, peer_address_type=0, peer_address=hci.Address("00:00:00:00:00:00"), advertising_channel_map=7, advertising_filter_policy=0))
        await host.send_command(hci.HCI_LE_Set_Advertising_Data_Command(advertising_data=data))
        await host.send_command(hci.HCI_LE_Set_Advertising_Enable_Command(advertising_enable=1)); print("phone advertises", flush=True)
        await asyncio.sleep(60)
threading.Thread(target=lambda: asyncio.run(simulate()), daemon=True).start(); time.sleep(6)
print(subprocess.run("btmgmt info | head; bluetoothctl show | head -8; bluetoothd --version", shell=True, capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL).stdout)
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
