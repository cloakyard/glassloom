"""Compare AT-SPI notification paths on a disposable desktop with synthetic input."""
from contextlib import contextmanager
from datetime import datetime
import json
import os
import subprocess
import tempfile
from typing import NamedTuple


class Route(NamedTuple):
    backend: str
    client: str
    surface: str
    reader_wayland: bool
    legacy: bool = False


# The reader always uses GDK on X for its modifier map. Independently vary
# whether libatspi sees WAYLAND_DISPLAY and which surface GPUI creates.
ROUTES = {
    "native": Route("wayland", "glassloom", "xdg_shell", True),
    "app-x11": Route("wayland", "glassloom", "xwayland", True),
    "reader-x11": Route("wayland", "glassloom", "xdg_shell", False),
    "both-x11": Route("wayland", "glassloom", "xwayland", False),
    "gtk": Route("wayland", "gtk", "xdg_shell", True),
    "x11": Route("x11", "glassloom", "x11", False),
    "legacy": Route("x11", "glassloom", "x11", False, True),
}


def configure(route, backend, client, command, reader, scale):
    spec = ROUTES[route]
    assert backend == spec.backend and client == spec.client, "wrong desktop or client for delivery comparison"
    reader.pop("ATSPI_USE_LEGACY_DEVICE", None)
    if not spec.reader_wayland:
        reader.pop("WAYLAND_DISPLAY", None)
    if spec.legacy:
        reader["ATSPI_USE_LEGACY_DEVICE"] = "1"
    env = os.environ.copy()
    if spec.surface == "xwayland":
        command.append("--x11")
        env["DISPLAY"] = reader["DISPLAY"]
        env["GPUI_X11_SCALE_FACTOR"] = scale
    return env


def focused_surface(backend, pid):
    """Record the actual client connection, independent of the requested route."""
    if backend == "x11":
        active = subprocess.check_output(["xdotool", "getactivewindow", "getwindowpid"], timeout=5)
        assert int(active) == pid, "the library does not own the active X11 window"
        return "x11"

    def focused(node):
        if node.get("focused"):
            yield node
        for child in node["nodes"] + node["floating_nodes"]:
            yield from focused(child)

    tree = json.loads(subprocess.check_output(["swaymsg", "-t", "get_tree"], timeout=5))
    window, = focused(tree)
    assert window["pid"] == pid and window["name"] == "Place Library"
    return window["shell"]


def accessibility_bus_address():
    from gi.repository import Gio

    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    address, = bus.call_sync("org.a11y.Bus", "/org/a11y/bus", "org.a11y.Bus", "GetAddress",
                             None, None, Gio.DBusCallFlags.NONE, 5000).unpack()
    return address


@contextmanager
def cache_signatures(sender):
    """Count the library's cache signal types during navigation, without reading node contents."""
    from gi.repository import Gio, GLib

    flags = Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION
    bus = Gio.DBusConnection.new_for_address_sync(accessibility_bus_address(), flags, None)
    counts = {"AddAccessible": {}, "RemoveAccessible": {}}

    def record(connection, source, path, interface, member, parameters):
        if member in counts:
            # Gio wraps the argument list in one extra tuple.
            signature = parameters.get_type_string()[1:-1]
            types = counts[member]
            types[signature] = types.get(signature, 0) + 1

    # Keep this observer separate from libatspi's own event processing.
    context = GLib.MainContext.new()
    context.push_thread_default()
    try:
        subscription = bus.signal_subscribe(sender, "org.a11y.atspi.Cache", None, "/org/a11y/atspi/cache",
                                            None, Gio.DBusSignalFlags.NONE, record)
    finally:
        context.pop_thread_default()
    try:
        yield counts
        while context.pending():
            context.iteration(False)
    finally:
        bus.signal_unsubscribe(subscription)
        bus.close_sync()


@contextmanager
def filter_headers(running):
    """Read method and signal headers only during the test's synthetic filter step."""
    command = ["dbus-monitor", "--address", accessibility_bus_address(), "--profile",
               "interface='org.a11y.atspi.DeviceEventController',member='NotifyListenersSync'",
               "interface='org.a11y.atspi.DeviceEventListener',member='NotifyEvent'",
               "interface='org.a11y.atspi.Event.Object',member='TextChanged'"]
    lines = []
    with tempfile.TemporaryFile(mode="w+t") as headers:
        with running(command, headers) as monitor:
            yield lines
            if monitor.poll() is not None:
                raise RuntimeError("Accessibility bus profile stopped during the filter step")
        headers.seek(0)
        lines.extend(headers)


def delivery_events(lines, start, end):
    """Keep the order of notifications, discarding timestamps, addresses and object paths."""
    signals = []
    for line in lines:
        fields = line.rstrip().split("\t")
        if len(fields) != 8 or fields[0] not in ("mc", "sig"):
            continue
        if not start <= datetime.fromtimestamp(float(fields[1])) < end:
            continue
        if fields[7] in ("TextChanged", "NotifyListenersSync", "NotifyEvent"):
            signals.append((fields[3], fields[7]))
    text_senders = {sender for sender, member in signals if member == "TextChanged"}
    if len(text_senders) != 1:
        raise ValueError("Expected one synthetic text source in the accessibility bus profile")
    return [member for sender, member in signals if sender in text_senders or member == "NotifyEvent"]
