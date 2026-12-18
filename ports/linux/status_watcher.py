"""Register one Lightbox tray item on a private test bus. Never claim a live shell's name."""
from pathlib import Path
import sys

from gi.repository import Gio, GLib

WATCHER = "org.kde.StatusNotifierWatcher"
out = Path(sys.argv[1])
bus = Gio.bus_get_sync(Gio.BusType.SESSION)
reply = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus",
                      "org.freedesktop.DBus", "RequestName", GLib.Variant("(su)", (WATCHER, 4)),
                      None, Gio.DBusCallFlags.NONE, 3000, None)
assert reply.unpack() == (1,), "The private test bus must have no tray watcher"
xml = f"""<node><interface name="{WATCHER}">
  <method name="RegisterStatusNotifierItem"><arg name="service" direction="in" type="s"/></method>
</interface></node>"""


def register(connection, sender, path, interface, method, params, invocation):
    service, = params.unpack()
    if service != sender:
        invocation.return_dbus_error("org.freedesktop.DBus.Error.InvalidArgs", "Expected the caller's bus name")
        return
    (out / "status-name").write_text(service)
    invocation.return_value(GLib.Variant("()", ()))


bus.register_object("/StatusNotifierWatcher", Gio.DBusNodeInfo.new_for_xml(xml).interfaces[0], register, None, None)
(out / "watcher-ready").touch()
GLib.MainLoop().run()
