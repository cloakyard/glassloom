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
  <signal name="SettingChanged"><arg type="s"/><arg type="s"/><arg type="v"/></signal>
</interface></node>
""")
pending = []
live = "--live" in sys.argv


def read(bus, sender, path, interface, method, args, invocation):
    namespace, key = args.unpack()
    if namespace == "org.gnome.desktop.interface" and key == "enable-animations":
        # Keep the request open. A serial reader never reaches contrast.
        pending.append(invocation)
    elif namespace == "org.freedesktop.appearance" and key in ("color-scheme", "contrast"):
        invocation.return_value(GLib.Variant("(v)", (GLib.Variant("u", 1),)))
    elif namespace == "org.freedesktop.appearance" and key == "reduced-motion":
        invocation.return_value(GLib.Variant("(v)", (GLib.Variant("u", 0),)))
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
        args = [sys.argv[1]] + (["--study"] if live else [])
        app = subprocess.Popen(args, stdout=stream, stderr=stream, env=dict(
            os.environ, GLASS_PREFERENCES="material", GLASS_STUDY_DESKTOP="1", XDG_RUNTIME_DIR=tmp))
    try:
        def expect(contrast, reduced=False, first=False):
            state = f"desktop contrast={str(contrast).lower()} dark=true"
            if live:
                state += f" reduced={str(reduced).lower()}"

            def poll():
                frames = [s for s in log.read_text().splitlines() if s.startswith("desktop contrast=")]
                if app.poll() is not None or (frames and (first or frames[-1] == state)):
                    loop.quit()
                return True

            timer = GLib.timeout_add(25, poll)
            timeout = GLib.timeout_add_seconds(15 if first else 4, loop.quit)
            loop.run()
            GLib.source_remove(timer)
            lines = log.read_text().splitlines()
            frames = [s for s in lines if s.startswith("desktop contrast=")]
            assert app.poll() is None and frames and frames[0 if first else -1] == state, (state, lines[-10:])
            GLib.source_remove(timeout)

        def change(key, value):
            animations = key == "enable-animations"
            namespace = "org.gnome.desktop.interface" if animations else "org.freedesktop.appearance"
            args = GLib.Variant("(ssv)", (namespace, key, GLib.Variant("b" if animations else "u", value)))
            bus.emit_signal(None, "/org/freedesktop/portal/desktop",
                            "org.freedesktop.portal.Settings", "SettingChanged", args)

        expect(True, first=True)
        assert pending, "No animation request from the desktop adapter"
        print("Dark appearance and high contrast applied on the first draw with motion still pending")
        if live:
            # The GNOME read is still blocked. Other live signals must get through.
            change("contrast", 0)
            expect(False)
            change("reduced-motion", 1)
            expect(False, True)
            pending.pop().return_value(GLib.Variant("(v)", (GLib.Variant("b", False),)))
            change("reduced-motion", 0)
            change("contrast", 1)
            expect(True, True)
            change("enable-animations", True)
            expect(True, False)
            print("Both motion preferences respected through a delayed reply and live contrast changes")
    finally:
        app.terminate()
        app.wait(timeout=5)
