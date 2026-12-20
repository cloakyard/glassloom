"""Under dbus-run-session and Xvfb, delay motion until after the first draw."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from gi.repository import Gio, GLib

settings = Gio.DBusNodeInfo.new_for_xml("""
<node><interface name="org.freedesktop.portal.Settings">
  <property name="version" type="u" access="read"/>
  <method name="Read">
    <arg type="s" direction="in"/><arg type="s" direction="in"/>
    <arg type="v" direction="out"/>
  </method>
</interface></node>
""")
pending = []


def read(bus, sender, path, interface, method, args, invocation):
    namespace, key = args.unpack()
    if namespace == "org.gnome.desktop.interface" and key == "enable-animations":
        # Keep the request open. A serial reader never reaches contrast.
        pending.append(invocation)
    elif namespace == "org.freedesktop.appearance" and key in ("color-scheme", "contrast"):
        invocation.return_value(GLib.Variant("(v)", (GLib.Variant("u", 1),)))
    else:
        invocation.return_dbus_error("org.freedesktop.portal.Error.NotFound", key)


bus = Gio.bus_get_sync(Gio.BusType.SESSION)
bus.register_object("/org/freedesktop/portal/desktop", settings.interfaces[0], read,
                    lambda *_: GLib.Variant("u", 1))
loop = GLib.MainLoop()
owner = Gio.bus_own_name_on_connection(bus, "org.freedesktop.portal.Desktop",
                                       Gio.BusNameOwnerFlags.DO_NOT_QUEUE,
                                       lambda *_: loop.quit(), lambda *_: sys.exit(1))
loop.run()
with tempfile.TemporaryDirectory() as tmp:
    log = Path(tmp) / "window.log"
    with log.open("w") as stream:
        app = subprocess.Popen([sys.argv[1]], stdout=stream, stderr=stream,
                               env=dict(os.environ, GLASS_PREFERENCES="material", XDG_RUNTIME_DIR=tmp))
    try:
        def drawn():
            if app.poll() is not None or "desktop contrast=" in log.read_text():
                loop.quit()
                return False
            return True

        GLib.timeout_add(30, drawn)
        GLib.timeout_add_seconds(15, loop.quit)
        loop.run()
        lines = log.read_text().splitlines()
        first = next((line for line in lines if line.startswith("desktop contrast=")), None)
        assert pending and first == "desktop contrast=true dark=true", (first, lines[-10:])
        print("Dark appearance and high contrast applied on the first draw with motion still pending")
    finally:
        app.terminate()
        app.wait(timeout=5)
